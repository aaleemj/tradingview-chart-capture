#!/usr/bin/env python3
"""Fetch OHLCV from MEXC and calculate key indicator levels."""
import json
import sys
import requests
import numpy as np
import pandas as pd

INTERVAL_MAP = {
    "1": "Min1", "5": "Min5", "15": "Min15", "30": "Min30",
    "60": "Min60", "240": "Hour4", "D": "Day1", "W": "Week1", "M": "Month1",
}

def fetch_klines(symbol="BTCUSDT", interval="15", limit=250):
    mexc_interval = INTERVAL_MAP.get(interval, "Min15")
    # Try futures API first for .P symbols
    clean_sym = symbol.replace(".P", "").replace(".", "")
    futures_sym = clean_sym.replace("USDT", "_USDT").replace("USDC", "_USDC")
    url = f"https://contract.mexc.com/api/v1/contract/kline/{futures_sym}?interval={mexc_interval}&limit={limit}"
    r = requests.get(url, timeout=10)
    data = r.json()
    
    if data.get("success") and data.get("data"):
        klines = data["data"]
        if "time" in klines:
            df = pd.DataFrame({
                "open": [float(x) for x in klines["open"]],
                "high": [float(x) for x in klines["high"]],
                "low": [float(x) for x in klines["low"]],
                "close": [float(x) for x in klines["close"]],
                "volume": [float(x) for x in klines["vol"]],
            })
            return df
    
    # Fallback: spot API
    url = f"https://api.mexc.com/api/v3/klines?symbol={clean_sym}&interval={interval}m&limit={limit}"
    r = requests.get(url, timeout=10)
    data = r.json()
    if isinstance(data, list) and len(data) > 0:
        df = pd.DataFrame(data, columns=["ts","open","high","low","close","volume","ct","qav","trades","tbbav","tbqav","ignore"])
        for col in ["open","high","low","close","volume"]:
            df[col] = df[col].astype(float)
        return df
    
    return None

def ema(series, length):
    return series.ewm(span=length, adjust=False).mean()

def sma(series, length):
    return series.rolling(window=length).mean()

def bollinger_bands(series, length=20, std=2):
    mid = sma(series, length)
    band = series.rolling(window=length).std() * std
    return mid + band, mid, mid - band

def rsi(series, length=14):
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = -delta.where(delta < 0, 0.0)
    avg_gain = gain.ewm(alpha=1/length, min_periods=length).mean()
    avg_loss = loss.ewm(alpha=1/length, min_periods=length).mean()
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

def stoch_rsi(series, rsi_len=14, stoch_len=14, k_smooth=3, d_smooth=3):
    rsi_val = rsi(series, rsi_len)
    stoch = (rsi_val - rsi_val.rolling(stoch_len).min()) / (rsi_val.rolling(stoch_len).max() - rsi_val.rolling(stoch_len).min()) * 100
    k = stoch.rolling(k_smooth).mean()
    d = k.rolling(d_smooth).mean()
    return k, d

def macd(series, fast=12, slow=26, signal=9):
    fast_ema = ema(series, fast)
    slow_ema = ema(series, slow)
    macd_line = fast_ema - slow_ema
    signal_line = ema(macd_line, signal)
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram

def calculate_levels(symbol="BTCUSDT", interval="15"):
    df = fetch_klines(symbol, interval)
    if df is None or len(df) == 0:
        return {"error": "Failed to fetch data"}
    
    close = df["close"]
    last = close.iloc[-1]
    high = df["high"].iloc[-1]
    low = df["low"].iloc[-1]
    opn = df["open"].iloc[-1]
    vol = df["volume"].iloc[-1]
    
    # Calculate all indicators
    ema9 = ema(close, 9).iloc[-1]
    ema12 = ema(close, 12).iloc[-1]
    sma50 = sma(close, 50).iloc[-1]
    sma200 = sma(close, 200).iloc[-1] if len(close) >= 200 else None
    
    bb_upper, bb_mid, bb_lower = bollinger_bands(close)
    
    rsi_val = rsi(close).iloc[-1]
    
    srsi_k, srsi_d = stoch_rsi(close)
    
    macd_line, macd_signal, macd_hist = macd(close)
    
    levels = {
        "symbol": symbol,
        "interval": interval,
        "price": {
            "last": round(last, 2),
            "open": round(opn, 2),
            "high": round(high, 2),
            "low": round(low, 2),
            "change_pct": round((last - opn) / opn * 100, 3),
        },
        "moving_averages": {
            "ema9": round(ema9, 2),
            "ema12": round(ema12, 2),
            "sma50": round(sma50, 2),
            "sma200": round(sma200, 2) if sma200 is not None else None,
        },
        "bollinger_bands": {
            "upper": round(bb_upper.iloc[-1], 2),
            "mid": round(bb_mid.iloc[-1], 2),
            "lower": round(bb_lower.iloc[-1], 2),
            "width": round((bb_upper.iloc[-1] - bb_lower.iloc[-1]) / bb_mid.iloc[-1] * 100, 3),
        },
        "rsi": {
            "value": round(rsi_val, 2),
            "signal": "oversold" if rsi_val < 30 else "overbought" if rsi_val > 70 else "neutral",
        },
        "stoch_rsi": {
            "k": round(srsi_k.iloc[-1], 2),
            "d": round(srsi_d.iloc[-1], 2),
            "signal": "oversold" if srsi_k.iloc[-1] < 20 else "overbought" if srsi_k.iloc[-1] > 80 else "neutral",
        },
        "macd": {
            "macd": round(macd_line.iloc[-1], 2),
            "signal": round(macd_signal.iloc[-1], 2),
            "histogram": round(macd_hist.iloc[-1], 2),
            "trend": "bullish" if macd_hist.iloc[-1] > 0 else "bearish",
        },
    }
    
    return levels

if __name__ == "__main__":
    symbol = sys.argv[1] if len(sys.argv) > 1 else "BTCUSDT"
    interval = sys.argv[2] if len(sys.argv) > 2 else "15"
    levels = calculate_levels(symbol, interval)
    print(json.dumps(levels, indent=2))
