#!/usr/bin/env python3
"""TradingView chart watcher - refreshes screenshots on a schedule.

Environment variables:
  SCREENSHOTONE_ACCESS_KEY   ScreenshotOne API key (required)
  TV_COOKIES_PATH            Path to TradingView cookies JSON file
  TV_SESSION_ID              TradingView session ID (alternative to cookies file)
  TV_SESSION_ID_SIGN         TradingView session ID sign (alternative to cookies file)
  TV_DISCORD_WEBHOOK_URL     Discord webhook URL for notifications (optional)
"""
import os
import sys
import time
import signal
import argparse
import importlib.util
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# Import functions from tv-screenshotone.py (using importlib for hyphenated filename)
import importlib.util
script_dir = Path(__file__).parent
tv_screenshot_path = script_dir / "tv-screenshotone.py"

spec = importlib.util.spec_from_file_location("tv_screenshot", tv_screenshot_path)
tv_screenshot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tv_screenshot)

fetch_screenshot = tv_screenshot.fetch_screenshot
load_cookies = tv_screenshot.load_cookies
discord_log = tv_screenshot.discord_log
DEFAULTS = tv_screenshot.DEFAULTS


# Config
WATCH_INTERVALS = ['1m', '3m', '5m', '15m']
REFRESH_EVERY = 60  # seconds
MAX_WORKERS = 4


class Watcher:
    def __init__(self, symbol, exchange, layout_id, output_dir, access_key, cookies_params):
        self.symbol = symbol
        self.exchange = exchange
        self.layout_id = layout_id
        self.output_dir = output_dir
        self.access_key = access_key
        self.cookies_params = cookies_params
        self.running = True
        self.cycle_count = 0

        # Setup signal handlers
        signal.signal(signal.SIGTERM, self._signal_handler)
        signal.signal(signal.SIGINT, self._signal_handler)

    def _signal_handler(self, signum, frame):
        """Handle shutdown signals gracefully."""
        sig_name = 'SIGTERM' if signum == signal.SIGTERM else 'SIGINT'
        print(f"\n[{self._timestamp()}] Received {sig_name}, shutting down gracefully...")
        self.running = False
        discord_log("stopped")

    def _timestamp(self):
        """Get current timestamp string."""
        from datetime import timezone
        return datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')

    def refresh_cycle(self):
        """Run one refresh cycle for all watched timeframes."""
        self.cycle_count += 1
        start_time = time.time()

        print(f"[{self._timestamp()}] Cycle #{self.cycle_count} — Refreshing {len(WATCH_INTERVALS)} timeframes...")

        results = []

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            futures = {}

            for interval in WATCH_INTERVALS:
                output_path = f"{self.output_dir}/{self.symbol}_{interval}.png"

                future = executor.submit(
                    fetch_screenshot,
                    self.symbol,
                    self.exchange,
                    interval,
                    self.layout_id,
                    output_path,
                    self.access_key,
                    self.cookies_params,
                    use_cache=True  # Use cache if fresh
                )
                futures[future] = interval

            # Collect results
            for future in futures:
                interval = futures[future]
                try:
                    result = future.result()
                    result['interval'] = interval
                    results.append(result)
                except Exception as e:
                    results.append({
                        'interval': interval,
                        'status': 'error',
                        'error': str(e),
                        'time': 0,
                    })

        # Log results
        success_count = sum(1 for r in results if r['status'] in ['success', 'cached'])
        fail_count = len(results) - success_count
        elapsed = time.time() - start_time

        for result in sorted(results, key=lambda x: x['interval']):
            interval = result['interval']
            status = result['status']

            if status in ['success', 'cached']:
                size_kb = result.get('size_kb', 0)
                fetch_time = result.get('time', 0)
                status_icon = '✓' if status == 'success' else '⚡'
                print(f"  {status_icon} {interval:4s}: {status:7s} {size_kb:6.1f}KB {fetch_time:5.2f}s")
                if status == 'success':
                    discord_log("watcher", self.symbol, interval, f"{fetch_time:.1f}s")
            else:
                error = result.get('error', 'unknown')
                print(f"  ✗ {interval:4s}: error ({error})")
                discord_log("error", f"{self.symbol} {interval} — {error}")

        status_emoji = '✓' if fail_count == 0 else '⚠'
        print(f"[{self._timestamp()}] {status_emoji} Cycle #{self.cycle_count} complete: {success_count}/{len(results)} OK, total {elapsed:.2f}s\n")

    def run(self):
        """Main watch loop."""
        print("=" * 60)
        print("📊 TradingView Chart Watcher")
        print("=" * 60)
        print(f"Symbol:     {self.exchange}:{self.symbol}")
        print(f"Timeframes: {', '.join(WATCH_INTERVALS)}")
        print(f"Refresh:    Every {REFRESH_EVERY}s")
        print(f"Output:     {self.output_dir}/")
        print(f"Workers:    {MAX_WORKERS} parallel")
        print(f"Started:    {self._timestamp()}")
        print("=" * 60)
        print()

        discord_log("started")

        try:
            while self.running:
                self.refresh_cycle()

                if not self.running:
                    break

                # Sleep until next cycle
                time.sleep(REFRESH_EVERY)

        except KeyboardInterrupt:
            print(f"\n[{self._timestamp()}] KeyboardInterrupt received, exiting...")

        print(f"[{self._timestamp()}] Watcher stopped after {self.cycle_count} cycles. Goodbye!")


def main():
    parser = argparse.ArgumentParser(
        description="TradingView chart watcher - continuously refreshes screenshots",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Watched timeframes: 1m, 3m, 5m, 15m (refreshed every 60 seconds)
Other timeframes (1h, 4h, 12h, 1D, 3D, 1W) are fetched on-demand via tv-screenshotone.py

Run in background:
  nohup python3 tv-screenshotone-watcher.py &> /tmp/tv-watcher.log &

Stop gracefully:
  kill -TERM $(pgrep -f tv-screenshotone-watcher.py)

Environment variables:
  SCREENSHOTONE_ACCESS_KEY   ScreenshotOne API key (required)
  TV_COOKIES_PATH            Path to TradingView cookies JSON file
  TV_SESSION_ID              TradingView session ID (alternative to cookies file)
  TV_SESSION_ID_SIGN         TradingView session ID sign (alternative to cookies file)
  TV_DISCORD_WEBHOOK_URL     Discord webhook URL for notifications (optional)
        """
    )
    parser.add_argument("--symbol", default=DEFAULTS["symbol"], help="Symbol to watch (default: BTCUSDT.P)")
    parser.add_argument("--exchange", default=DEFAULTS["exchange"], help="Exchange (default: MEXC)")
    parser.add_argument("--layout", default=DEFAULTS["layout_id"], help="TradingView layout ID")
    parser.add_argument("--output-dir", default=DEFAULTS["output_dir"], help="Output directory")
    parser.add_argument("--cookies-path", default=DEFAULTS["cookies_path"], help="Path to cookies JSON")

    args = parser.parse_args()

    # Get access key (required)
    access_key = os.environ.get('SCREENSHOTONE_ACCESS_KEY')
    if not access_key:
        print("ERROR: SCREENSHOTONE_ACCESS_KEY environment variable is not set.", file=sys.stderr)
        print("Get your API key at https://screenshotone.com", file=sys.stderr)
        sys.exit(1)

    # Load cookies
    cookies_params = load_cookies(args.cookies_path)

    # Ensure output dir exists
    os.makedirs(args.output_dir, exist_ok=True)

    # Create and run watcher
    watcher = Watcher(
        symbol=args.symbol,
        exchange=args.exchange,
        layout_id=args.layout,
        output_dir=args.output_dir,
        access_key=access_key,
        cookies_params=cookies_params
    )

    watcher.run()


if __name__ == "__main__":
    main()
