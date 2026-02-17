#!/usr/bin/env python3
"""Fast TradingView chart screenshot using free embed widget — no auth required.
Two-panel layout: main chart + oscillators. Single browser instance.
Can be used as CLI or imported as a module."""
import json
import argparse
import os
import sys
import time

# Graceful import (playwright may not be installed)
try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False

DEFAULTS = {
    "symbol": "BTCUSDT.P",
    "exchange": "MEXC",
    "interval": "15",
    "theme": "dark",
    "width": 1400,
    "height": 900,
}

INDICATOR_MAP = {
    "ema9":    {"id": "MAExp@tv-basicstudies", "inputs": {"length": 9}},
    "ema12":   {"id": "MAExp@tv-basicstudies", "inputs": {"length": 12}},
    "ema21":   {"id": "MAExp@tv-basicstudies", "inputs": {"length": 21}},
    "ema50":   {"id": "MAExp@tv-basicstudies", "inputs": {"length": 50}},
    "ema200":  {"id": "MAExp@tv-basicstudies", "inputs": {"length": 200}},
    "sma9":    {"id": "MASimple@tv-basicstudies", "inputs": {"length": 9}},
    "sma20":   {"id": "MASimple@tv-basicstudies", "inputs": {"length": 20}},
    "sma50":   {"id": "MASimple@tv-basicstudies", "inputs": {"length": 50}},
    "sma200":  {"id": "MASimple@tv-basicstudies", "inputs": {"length": 200}},
    "bb":      {"id": "BB@tv-basicstudies", "inputs": {"length": 20, "stdDev": 2}},
    "rsi":     {"id": "RSI@tv-basicstudies"},
    "srsi":    {"id": "StochasticRSI@tv-basicstudies"},
    "macd":    {"id": "MACD@tv-basicstudies"},
    "vol":     {"id": "Volume@tv-basicstudies"},
    "vwap":    {"id": "VWAP@tv-basicstudies"},
}

PANEL1_INDICATORS = ["ema9", "ema12", "sma50", "sma200", "bb"]
PANEL2_INDICATORS = ["macd", "srsi", "rsi"]


def build_studies(indicator_names):
    """Convert indicator names to TV widget config format."""
    studies = []
    for name in indicator_names:
        name = name.lower().strip()
        if name in INDICATOR_MAP:
            studies.append(INDICATOR_MAP[name])
    return studies


def build_html(exchange, symbol, interval, studies, theme):
    """Build HTML page with TradingView widget."""
    config = json.dumps({
        "autosize": True,
        "symbol": f"{exchange}:{symbol}",
        "interval": interval,
        "timezone": "Asia/Dubai",
        "theme": theme,
        "style": "1",
        "locale": "en",
        "container_id": "tv_chart",
        "enable_publishing": False,
        "hide_side_toolbar": True,
        "allow_symbol_change": False,
        "save_image": False,
        "studies": studies,
    })
    return """<!DOCTYPE html>
<html><head>
<style>
html, body { margin:0; padding:0; width:100%; height:100%; overflow:hidden; background:#131722; }
#tv_chart { position:absolute; top:0; left:0; right:0; bottom:0; }
</style>
</head><body>
<div id="tv_chart"></div>
<script src="https://s3.tradingview.com/tv.js"></script>
<script>
new TradingView.widget(WIDGET_CONFIG);
</script>
</body></html>""".replace("WIDGET_CONFIG", config)


def capture(symbol, exchange, interval, output_dir, panels=None, width=1400, theme="dark"):
    """Capture chart screenshots using free widget (importable function).
    
    Args:
        symbol: Trading pair (e.g., 'BTCUSDT.P')
        exchange: Exchange name (e.g., 'MEXC')
        interval: Timeframe (e.g., '15', '1h', '1D')
        output_dir: Directory to save screenshots (will create panel1.png and panel2.png)
        panels: Optional list of (indicators, height) tuples
        width: Viewport width (default: 1400)
        theme: 'dark' or 'light' (default: 'dark')
    
    Returns:
        dict: {
            'status': 'ok' | 'error',
            'paths': [path1, path2, ...],
            'time': elapsed_seconds,
            'method': 'free-widget',
            'error': error_message (if applicable)
        }
    """
    start_time = time.time()
    
    if not PLAYWRIGHT_AVAILABLE:
        return {
            'status': 'error',
            'paths': [],
            'time': time.time() - start_time,
            'method': 'free-widget',
            'error': 'Playwright not installed'
        }
    
    # Default panels if not specified
    if panels is None:
        panels = [
            (PANEL1_INDICATORS, 900),
            (PANEL2_INDICATORS, 700)
        ]
    
    # Normalize interval
    interval_map = {'1': '1', '5': '5', '15': '15', '30': '30', '60': '60',
                    '240': '240', '1D': '1D', '1W': '1W', '1M': '1M',
                    'D': '1D', 'W': '1W', 'M': '1M',
                    '1h': '60', '4h': '240', '1d': '1D', '1w': '1W'}
    interval = interval_map.get(str(interval), str(interval))
    
    # Determine base output path
    interval_label = interval
    if interval == '60':
        interval_label = '1h'
    elif interval == '240':
        interval_label = '4h'
    elif interval == '720':
        interval_label = '12h'
    elif interval.isdigit():
        interval_label = f'{interval}m'
    
    outbase = f'{output_dir}/{symbol}_{interval_label}'
    
    # Ensure output directory exists
    os.makedirs(output_dir, exist_ok=True)
    
    captured_paths = []
    
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            
            for i, (panel_indicators, panel_height) in enumerate(panels):
                panel_num = i + 1
                studies = build_studies(panel_indicators)
                outfile = f"{outbase}-panel{panel_num}.png"
                
                html = build_html(exchange, symbol, interval, studies, theme)
                page = browser.new_page(viewport={"width": width, "height": panel_height})
                page.set_content(html)
                
                # Wait for iframe to appear (TV widget creates it)
                try:
                    page.wait_for_selector("iframe", timeout=10000)
                    # Wait for iframe to load content (networkidle-like)
                    frame = page.frame_locator("iframe").first
                    frame.locator("canvas").first.wait_for(timeout=12000)
                    # Short stabilization for indicators to draw
                    page.wait_for_timeout(2000)
                except Exception:
                    # Fallback wait
                    page.wait_for_timeout(5000)
                
                iframe_el = page.query_selector("iframe")
                if iframe_el:
                    iframe_el.screenshot(path=outfile)
                else:
                    page.screenshot(path=outfile, full_page=False)
                
                captured_paths.append(outfile)
                page.close()
            
            browser.close()
        
        return {
            'status': 'ok',
            'paths': captured_paths,
            'time': time.time() - start_time,
            'method': 'free-widget'
        }
    
    except Exception as e:
        return {
            'status': 'error',
            'paths': captured_paths,
            'time': time.time() - start_time,
            'method': 'free-widget',
            'error': str(e)
        }


def main():
    """CLI entry point."""
    if not PLAYWRIGHT_AVAILABLE:
        print('ERROR: Playwright not installed', file=sys.stderr)
        sys.exit(1)
    
    parser = argparse.ArgumentParser(description="Fast TradingView chart screenshot (free widget)")
    parser.add_argument("symbol", nargs="?", default=DEFAULTS["symbol"])
    parser.add_argument("-e", "--exchange", default=DEFAULTS["exchange"])
    parser.add_argument("-i", "--interval", default=DEFAULTS["interval"])
    parser.add_argument("-o", "--output", default="/tmp/tv-charts")
    parser.add_argument("--panel1", nargs="+", default=PANEL1_INDICATORS)
    parser.add_argument("--panel2", nargs="+", default=PANEL2_INDICATORS)
    parser.add_argument("--single", action="store_true", help="Only capture panel 1")
    parser.add_argument("--width", type=int, default=DEFAULTS["width"])
    parser.add_argument("--theme", default=DEFAULTS["theme"], choices=["dark", "light"])
    args = parser.parse_args()
    
    # Build panels config
    panels = [(args.panel1, 900)]
    if not args.single and args.panel2:
        panels.append((args.panel2, 700))
    
    print(f'Capturing: {args.exchange}:{args.symbol} {args.interval} (free widget, {len(panels)} panels)')
    result = capture(args.symbol, args.exchange, args.interval, args.output, panels, args.width, args.theme)
    
    if result['status'] == 'ok':
        for path in result['paths']:
            print(f"Saved: {path}")
        print(f"Done | {args.exchange}:{args.symbol} | {args.interval} | Panels: {len(result['paths'])} | {result['time']:.2f}s")
        sys.exit(0)
    else:
        print(f"ERROR: {result.get('error', 'Unknown error')}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
