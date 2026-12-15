import time
import asyncio
import pandas as pd
from strategy import CANDLE_CACHE, async_fetch_candles_df, rsi_calc

# ⚙️ 1. UI CONFIGURATION
TESTING_STRATEGIES_UI = [
    {"key": "BS-BUY", "label": "🧪 7. TEST BUY", "color": "#f472b6"},
    {"key": "BS-SELL", "label": "🧪 8. TEST SELL", "color": "#fb7185"}
]

# ⚙️ 2. TESTING LOGIC FUNCTION
async def async_get_test_signal(sym, live_price):
    global CANDLE_CACHE
    current_time = time.time()

    needs_refresh = (current_time - CANDLE_CACHE[sym]["last_fetch_time"]) > 5

    if needs_refresh or CANDLE_CACHE[sym]["1m"] is None:
        results = await asyncio.gather(
            async_fetch_candles_df(sym, "15m", limit=800),
            async_fetch_candles_df(sym, "5m", limit=800),
            async_fetch_candles_df(sym, "1m", limit=800)
        )
        CANDLE_CACHE[sym]["15m"] = results[0]
        CANDLE_CACHE[sym]["5m"] = results[1]
        CANDLE_CACHE[sym]["1m"] = results[2]
        CANDLE_CACHE[sym]["last_fetch_time"] = current_time

    df_15m = CANDLE_CACHE[sym]["15m"].copy() if CANDLE_CACHE[sym]["15m"] is not None else None
    df_5m = CANDLE_CACHE[sym]["5m"].copy() if CANDLE_CACHE[sym]["5m"] is not None else None
    df_1m = CANDLE_CACHE[sym]["1m"].copy() if CANDLE_CACHE[sym]["1m"] is not None else None

    if df_15m is None or df_5m is None or df_1m is None:
        return None
    if df_15m.empty or df_5m.empty or df_1m.empty:
        return None

    # Live candle update
    df_15m.at[df_15m.index[-1], "close"] = live_price
    df_5m.at[df_5m.index[-1], "close"] = live_price

    last_idx = df_1m.index[-1]
    df_1m.at[last_idx, "close"] = live_price

    if live_price > df_1m.at[last_idx, "high"]:
        df_1m.at[last_idx, "high"] = live_price
    if live_price < df_1m.at[last_idx, "low"]:
        df_1m.at[last_idx, "low"] = live_price

    # Indicators Calculation
    df_1m["RSI"] = rsi_calc(df_1m["close"])

    # Last Closed Candle
    last_closed_candle = df_1m.iloc[-2]

    open_1m = float(last_closed_candle["open"])
    high_1m = float(last_closed_candle["high"])
    low_1m = float(last_closed_candle["low"])
    
    curr_rsi = float(last_closed_candle["RSI"])

    # 🚀 Strict Candle Size Filter with XAUT support
    candle_size = abs(high_1m - low_1m)
    if "BTC" in sym.upper():
        if candle_size > 100: return None
    elif "ETH" in sym.upper():
        if candle_size > 2: return None
    elif "XAUT" in sym.upper():
        if candle_size > 5: return None

    s_key = ""
    side = ""
    raw_entry = 0.0
    raw_sl = 0.0
    
    # Check RSI Range (35 to 65)
    if 35 <= curr_rsi <= 65:
        # 🚀 BS-BUY LOGIC (Open == Low)
        if round(open_1m, 2) == round(low_1m, 2):
            s_key = "BS-BUY"
            side = "buy"
            raw_entry = high_1m
            raw_sl = low_1m

        # 🚀 BS-SELL LOGIC (Open == High)
        elif round(open_1m, 2) == round(high_1m, 2):
            s_key = "BS-SELL"
            side = "sell"
            raw_entry = low_1m
            raw_sl = high_1m

    rsi_1m = round(curr_rsi, 2)
    rsi_5m = round(rsi_calc(df_5m["close"]).iloc[-1], 2)
    rsi_15m = round(rsi_calc(df_15m["close"]).iloc[-1], 2)
    
    return {
        "s_key": s_key,
        "side": side,
        "raw_entry": raw_entry,
        "raw_sl": raw_sl,
        "rsi_1m": rsi_1m,
        "rsi_5m": rsi_5m,
        "rsi_15m": rsi_15m,
        "c_time": df_1m["time"].iloc[-2],
        "override_pending": True 
    }
