#!/usr/bin/env python3
"""Unified TradingView chart screenshot wrapper with automatic fallback chain.

Fallback chain:
1. Cache check: /tmp/tv-charts/{SYMBOL}_{TF}.png (<60s old)
2. ScreenshotOne API (Pro layout, zero server load)
   - If quota error (HTTP 429) or file too small (<100KB) → fallback to 3a
3a. Playwright + cookies (Pro layout, local browser)
   - If auth fails → fallback to 3b
3b. Free widget (basic indicators, no auth required, always works)

Output: JSON to stdout with method used and status.

Environment variables:
  SCREENSHOTONE_ACCESS_KEY   ScreenshotOne API key (required for method 2)
  TV_COOKIES_PATH            Path to TradingView cookies JSON file
  TV_SESSION_ID              TradingView session ID (alternative to cookies file)
  TV_SESSION_ID_SIGN         TradingView session ID sign (alternative to cookies file)
"""
import argparse
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent


def _import_module(filename):
    """Import a hyphenated Python file by path."""
    module_name = filename.replace('-', '_').replace('.py', '')
    spec = importlib.util.spec_from_file_location(module_name, SCRIPT_DIR / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

# Timeframe label mapping
TF_LABEL = {
    "1": "1m", "1m": "1m",
    "3": "3m", "3m": "3m",
    "5": "5m", "5m": "5m",
    "15": "15m", "15m": "15m",
    "30": "30m", "30m": "30m",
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
    "output_dir": "/tmp/tv-charts",
    "cache_ttl": 60,  # seconds
}


def is_cache_valid(output_path, ttl=60):
    """Check if cached screenshot exists and is fresh."""
    try:
        if not os.path.exists(output_path):
            return False
        age = time.time() - os.path.getmtime(output_path)
        return age < ttl
    except:
        return False


def check_cache(symbol, interval_label, output_dir):
    """Step 1: Check for valid cache."""
    cache_path = f"{output_dir}/{symbol}_{interval_label}.png"

    if is_cache_valid(cache_path, DEFAULTS['cache_ttl']):
        size_kb = os.path.getsize(cache_path) / 1024
        return {
            'method': 'cache',
            'status': 'ok',
            'paths': [cache_path],
            'time': 0.0,
            'size_kb': size_kb
        }

    return None


def try_screenshotone(symbol, exchange, interval, output_path, no_cache=False):
    """Step 2: Try ScreenshotOne API."""
    print("Trying: ScreenshotOne API...", file=sys.stderr)

    try:
        mod = _import_module('tv-screenshotone.py')
        fetch_screenshot = mod.fetch_screenshot
        load_cookies = mod.load_cookies

        access_key = os.environ.get('SCREENSHOTONE_ACCESS_KEY')
        if not access_key:
            print("  ScreenshotOne: SCREENSHOTONE_ACCESS_KEY not set, skipping", file=sys.stderr)
            return None

        cookies_path = os.environ.get(
            'TV_COOKIES_PATH',
            os.path.expanduser('~/.config/tradingview-cookies.json')
        )
        cookies_params = load_cookies(cookies_path)
        layout_id = 'BnrzUw5y'

        result = fetch_screenshot(
            symbol, exchange, interval, layout_id,
            output_path, access_key, cookies_params,
            use_cache=not no_cache
        )

        # Check result
        if result['status'] == 'error':
            error_msg = result.get('error', '')
            # HTTP 429 = quota error
            if 'HTTP 429' in error_msg or '429' in error_msg:
                print(f"  ScreenshotOne quota exhausted", file=sys.stderr)
                return None
            else:
                print(f"  ScreenshotOne error: {error_msg}", file=sys.stderr)
                return None

        # Check file size (login page is usually <100KB, real chart >150KB)
        if result.get('size_kb', 0) < 100:
            print(f"  ScreenshotOne: file too small ({result.get('size_kb', 0):.1f}KB, likely login page)", file=sys.stderr)
            return None

        # Success!
        print(f"  ScreenshotOne: success ({result.get('size_kb', 0):.1f}KB, {result.get('time', 0):.2f}s)", file=sys.stderr)
        return {
            'method': 'screenshotone',
            'status': 'ok',
            'paths': [output_path],
            'time': result.get('time', 0),
            'size_kb': result.get('size_kb', 0)
        }

    except ImportError as e:
        print(f"  ScreenshotOne: import error ({e})", file=sys.stderr)
        return None
    except Exception as e:
        print(f"  ScreenshotOne: exception ({e})", file=sys.stderr)
        return None


def try_playwright(symbol, exchange, interval, output_path):
    """Step 3a: Try Playwright with cookies."""
    print("Trying: Playwright + cookies...", file=sys.stderr)

    try:
        mod = _import_module('tv-playwright.py')
        result = mod.capture(symbol, exchange, interval, output_path)

        if result['status'] == 'auth_error':
            print(f"  Playwright: auth failed (cookies expired)", file=sys.stderr)
            return None
        elif result['status'] == 'error':
            print(f"  Playwright: error ({result.get('error', 'unknown')})", file=sys.stderr)
            return None

        # Success!
        print(f"  Playwright: success ({result.get('size_kb', 0):.1f}KB, {result.get('time', 0):.2f}s)", file=sys.stderr)
        return {
            'method': 'playwright',
            'status': 'ok',
            'paths': [output_path],
            'time': result.get('time', 0),
            'size_kb': result.get('size_kb', 0)
        }

    except ImportError as e:
        print(f"  Playwright: not available ({e})", file=sys.stderr)
        return None
    except Exception as e:
        print(f"  Playwright: exception ({e})", file=sys.stderr)
        return None


def try_free_widget(symbol, exchange, interval, output_dir):
    """Step 3b: Try free widget (always works)."""
    print("Trying: Free widget fallback...", file=sys.stderr)

    try:
        mod = _import_module('tv-free-widget.py')
        result = mod.capture(symbol, exchange, interval, output_dir)

        if result['status'] == 'error':
            print(f"  Free widget: error ({result.get('error', 'unknown')})", file=sys.stderr)
            return {
                'method': 'free-widget',
                'status': 'error',
                'paths': [],
                'time': result.get('time', 0),
                'error': result.get('error', 'unknown')
            }

        # Success (but degraded — no Pro layout)
        print(f"  Free widget: success ({len(result.get('paths', []))} panels, {result.get('time', 0):.2f}s)", file=sys.stderr)
        return {
            'method': 'free-widget',
            'status': 'degraded',  # Works but not Pro layout
            'paths': result.get('paths', []),
            'time': result.get('time', 0)
        }

    except ImportError as e:
        print(f"  Free widget: not available ({e})", file=sys.stderr)
        return {
            'method': 'free-widget',
            'status': 'error',
            'paths': [],
            'time': 0,
            'error': f'Import error: {e}'
        }
    except Exception as e:
        print(f"  Free widget: exception ({e})", file=sys.stderr)
        return {
            'method': 'free-widget',
            'status': 'error',
            'paths': [],
            'time': 0,
            'error': str(e)
        }


def main():
    parser = argparse.ArgumentParser(
        description="Unified TradingView chart screenshot with automatic fallback",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Fallback chain:
  1. Cache (<60s old)
  2. ScreenshotOne API (Pro layout)
  3. Playwright + cookies (Pro layout) → if auth fails:
  4. Free widget (basic indicators, always works)

Environment variables:
  SCREENSHOTONE_ACCESS_KEY   ScreenshotOne API key (required for method 2)
  TV_COOKIES_PATH            Path to TradingView cookies JSON file
  TV_SESSION_ID              TradingView session ID (alternative to cookies file)
  TV_SESSION_ID_SIGN         TradingView session ID sign (alternative to cookies file)

Examples:
  %(prog)s                                # Default: BTCUSDT.P 15m
  %(prog)s ETHUSDT.P -i 1h                # Custom symbol/TF
  %(prog)s --method playwright            # Force specific method
  %(prog)s --no-cache                     # Skip cache, fetch fresh
        """
    )
    parser.add_argument("symbol", nargs="?", default=DEFAULTS["symbol"], help="Symbol (default: BTCUSDT.P)")
    parser.add_argument("-e", "--exchange", default=DEFAULTS["exchange"], help="Exchange (default: MEXC)")
    parser.add_argument("-i", "--interval", default=DEFAULTS["interval"], help="Timeframe (default: 15)")
    parser.add_argument("-o", "--output-dir", default=DEFAULTS["output_dir"], help="Output directory")
    parser.add_argument("--no-cache", action="store_true", help="Skip cache check, fetch fresh")
    parser.add_argument("--method", choices=['screenshotone', 'playwright', 'free-widget'],
                        help="Force specific method (skip fallback chain)")

    args = parser.parse_args()

    # Normalize interval label
    interval_str = str(args.interval).lower()
    interval_label = TF_LABEL.get(interval_str, f"{interval_str}m" if interval_str.isdigit() else interval_str)

    output_path = f"{args.output_dir}/{args.symbol}_{interval_label}.png"
    result = None

    # If method is forced, skip chain
    if args.method == 'screenshotone':
        result = try_screenshotone(args.symbol, args.exchange, args.interval, output_path, no_cache=True)
    elif args.method == 'playwright':
        result = try_playwright(args.symbol, args.exchange, args.interval, output_path)
    elif args.method == 'free-widget':
        result = try_free_widget(args.symbol, args.exchange, args.interval, args.output_dir)
    else:
        # Execute fallback chain
        # Step 1: Cache
        if not args.no_cache:
            result = check_cache(args.symbol, interval_label, args.output_dir)
            if result:
                print(f"Using cached screenshot ({result.get('size_kb', 0):.1f}KB)", file=sys.stderr)

        # Step 2: ScreenshotOne
        if not result:
            result = try_screenshotone(args.symbol, args.exchange, args.interval, output_path, no_cache=args.no_cache)

        # Step 3a: Playwright
        if not result:
            result = try_playwright(args.symbol, args.exchange, args.interval, output_path)

        # Step 3b: Free widget (last resort)
        if not result:
            result = try_free_widget(args.symbol, args.exchange, args.interval, args.output_dir)

    # Output result as JSON
    if result:
        print(json.dumps(result, indent=2))

        # Exit code: 0 = ok, 1 = degraded (free widget), 2 = error
        if result['status'] == 'ok':
            sys.exit(0)
        elif result['status'] == 'degraded':
            sys.exit(1)
        else:
            sys.exit(2)
    else:
        # Complete failure
        print(json.dumps({
            'method': 'none',
            'status': 'error',
            'paths': [],
            'time': 0,
            'error': 'All methods failed'
        }, indent=2))
        sys.exit(2)


if __name__ == "__main__":
    main()
