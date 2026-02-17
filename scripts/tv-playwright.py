#!/usr/bin/env python3
"""TradingView Pro chart screenshot — loads saved layout with cookie auth.
Uses render detection instead of fixed sleep. Single screenshot per TF.
Can be used as CLI or imported as a module.

Environment variables:
  TV_COOKIES_PATH    Path to TradingView cookies JSON file
                     (default: ~/.config/tradingview-cookies.json)
  TV_SESSION_ID      TradingView session ID (alternative to cookies file)
  TV_SESSION_ID_SIGN TradingView session ID sign (alternative to cookies file)
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

# Graceful import (playwright may not be installed)
try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False

DEFAULT_LAYOUT = 'BnrzUw5y'

# Cookie file path from env var, defaulting to ~/.config/tradingview-cookies.json
COOKIE_FILE = os.environ.get(
    'TV_COOKIES_PATH',
    os.path.expanduser('~/.config/tradingview-cookies.json')
)


def _load_cookies_from_env():
    """Build a minimal cookie list from TV_SESSION_ID / TV_SESSION_ID_SIGN env vars."""
    session_id = os.environ.get('TV_SESSION_ID')
    session_id_sign = os.environ.get('TV_SESSION_ID_SIGN')
    if not (session_id and session_id_sign):
        return None
    return [
        {"name": "sessionid", "value": session_id, "domain": ".tradingview.com",
         "path": "/", "secure": True, "httpOnly": True},
        {"name": "sessionid_sign", "value": session_id_sign, "domain": ".tradingview.com",
         "path": "/", "secure": True, "httpOnly": True},
        {"name": "cookiePrivacyPreferenceBannerProduction", "value": "consented",
         "domain": ".tradingview.com", "path": "/"},
    ]


def capture(symbol, exchange, interval, output_path):
    """Capture chart screenshot (importable function).

    Args:
        symbol: Trading pair (e.g., 'BTCUSDT.P')
        exchange: Exchange name (e.g., 'MEXC')
        interval: Timeframe (e.g., '15', '1h', '1D')
        output_path: Full path to save screenshot

    Returns:
        dict: {
            'status': 'ok' | 'auth_error' | 'error',
            'path': output_path,
            'time': elapsed_seconds,
            'method': 'playwright',
            'error': error_message (if applicable)
        }
    """
    start_time = time.time()

    if not PLAYWRIGHT_AVAILABLE:
        return {
            'status': 'error',
            'path': output_path,
            'time': time.time() - start_time,
            'method': 'playwright',
            'error': 'Playwright not installed'
        }

    # Map interval names
    interval_map = {'1': '1', '5': '5', '15': '15', '30': '30', '60': '60',
                    '240': '240', '1D': '1D', '1W': '1W', '1M': '1M',
                    'D': '1D', 'W': '1W', 'M': '1M',
                    '1h': '60', '4h': '240', '1d': '1D', '1w': '1W'}
    interval = interval_map.get(str(interval), str(interval))

    # Normalize symbol format
    if ':' not in symbol:
        symbol = f'{exchange}:{symbol}'

    # Load cookies: try file first, then env vars
    cookies = None
    cookie_file = Path(COOKIE_FILE)

    if cookie_file.exists():
        try:
            cookies = json.loads(cookie_file.read_text())
        except Exception as e:
            print(f"Warning: Failed to load cookies from {COOKIE_FILE}: {e}", file=sys.stderr)

    if not cookies:
        cookies = _load_cookies_from_env()

    if not cookies:
        return {
            'status': 'error',
            'path': output_path,
            'time': time.time() - start_time,
            'method': 'playwright',
            'error': (
                f'No cookies available. Set TV_COOKIES_PATH (cookie JSON file), '
                f'or TV_SESSION_ID + TV_SESSION_ID_SIGN env vars.'
            )
        }

    url = f'https://www.tradingview.com/chart/{DEFAULT_LAYOUT}/?symbol={symbol}&interval={interval}'

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox', '--disable-gpu'])
            ctx = browser.new_context(
                viewport={'width': 1920, 'height': 1080},
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
            )
            ctx.add_cookies(cookies)
            page = ctx.new_page()

            page.goto(url, wait_until='domcontentloaded', timeout=60000)

            # Cookie validation: check if we're logged in
            # Pro users have a user menu button, login page doesn't
            try:
                page.wait_for_selector('[data-name="header-user-menu-button"]', timeout=3000)
            except:
                # Login button/page detected, cookies expired
                browser.close()
                return {
                    'status': 'auth_error',
                    'path': output_path,
                    'time': time.time() - start_time,
                    'method': 'playwright',
                    'error': 'Authentication failed - cookies expired'
                }

            # Render detection: wait for chart to fully load
            try:
                # Wait for any canvas (chart renders on canvas)
                page.wait_for_selector('canvas', timeout=15000)
                # Wait for the chart header with price data (confirms data loaded)
                page.wait_for_selector('[class*="headerRow"]', timeout=10000)
                # Short stabilization for indicators to finish drawing
                page.wait_for_timeout(2000)
            except Exception as e1:
                try:
                    # Fallback: wait for title to contain price (e.g. "70,500")
                    page.wait_for_function('document.title.match(/[\\d,]+\\.\\d/)', timeout=10000)
                    page.wait_for_timeout(2000)
                except Exception as e2:
                    # Final fallback
                    page.wait_for_timeout(5000)

            # Dismiss popups (including Valentine's Day / promo modals)
            page.keyboard.press('Escape')
            page.wait_for_timeout(300)
            page.add_style_tag(content='''
                [class*="modal"], [class*="popup"], [class*="promo"],
                [class*="toast"], [class*="notice"], [class*="banner"],
                [class*="promotion"], [class*="dialog"], [class*="sale"],
                [class*="valentine"], [class*="Valentine"], [class*="offer"],
                [data-dialog-name], .tv-dialog, .js-dialog,
                div[role="dialog"], [class*="backdrop"], [class*="Backdrop"],
                [class*="snackbar"], [class*="bottomWidgetBar"] {
                    display: none !important;
                    visibility: hidden !important;
                }
            ''')
            page.wait_for_timeout(200)

            # Scroll chart to latest candle (End key)
            page.keyboard.press('End')
            page.wait_for_timeout(500)

            # Get chart element for clean screenshot (no sidebar/header)
            chart_el = page.query_selector('.chart-container') or \
                       page.query_selector('[class*="chart-markup-table"]')

            # Ensure output directory exists
            os.makedirs(os.path.dirname(output_path), exist_ok=True)

            if chart_el:
                chart_el.screenshot(path=output_path)
            else:
                page.screenshot(path=output_path, full_page=False)

            browser.close()

        return {
            'status': 'ok',
            'path': output_path,
            'time': time.time() - start_time,
            'method': 'playwright',
            'size_kb': os.path.getsize(output_path) / 1024
        }

    except Exception as e:
        return {
            'status': 'error',
            'path': output_path,
            'time': time.time() - start_time,
            'method': 'playwright',
            'error': str(e)
        }


def main():
    """CLI entry point."""
    if not PLAYWRIGHT_AVAILABLE:
        print('ERROR: Playwright not installed', file=sys.stderr)
        sys.exit(1)

    parser = argparse.ArgumentParser(description='TradingView Pro chart screenshot')
    parser.add_argument('symbol', nargs='?', default='BTCUSDT.P', help='Symbol (e.g., BTCUSDT.P)')
    parser.add_argument('-e', '--exchange', default='MEXC', help='Exchange (default: MEXC)')
    parser.add_argument('-i', '--interval', default='15', help='Timeframe (1,5,15,30,60,240,1D,1W)')
    parser.add_argument('-l', '--layout', default=DEFAULT_LAYOUT, help='Layout ID')
    parser.add_argument('-o', '--output', help='Output path (default: /tmp/tv-charts/{SYMBOL}_{TF}.png)')
    args = parser.parse_args()

    # Determine output path
    if args.output:
        output_path = args.output
    else:
        # Use standard naming convention
        interval_label = args.interval
        if args.interval in ['60', '1h']:
            interval_label = '1h'
        elif args.interval in ['240', '4h']:
            interval_label = '4h'
        elif args.interval in ['720', '12h']:
            interval_label = '12h'
        elif args.interval.isdigit():
            interval_label = f'{args.interval}m'

        output_path = f'/tmp/tv-charts/{args.symbol}_{interval_label}.png'

    print(f'Capturing: {args.exchange}:{args.symbol} {args.interval}')
    result = capture(args.symbol, args.exchange, args.interval, output_path)

    if result['status'] == 'ok':
        print(f"Saved: {result['path']} ({result['size_kb']:.1f}KB, {result['time']:.2f}s)")
        sys.exit(0)
    elif result['status'] == 'auth_error':
        print(f"ERROR: {result['error']}", file=sys.stderr)
        sys.exit(2)
    else:
        print(f"ERROR: {result.get('error', 'Unknown error')}", file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
