import pandas as pd
import aiohttp
import asyncio
import time
import numpy as np
import socket # 🔥 NAYA: Render ke network issue ko fix karne ke liye

BASE_URL = "https://api.india.delta.exchange"

CANDLE_CACHE = {
    "BTCUSD": {"1m": None, "5m": None, "15m": None, "last_fetch_time": 0},
    "ETHUSD": {"1m": None, "5m": None, "15m": None, "last_fetch_time": 0},
    "XAUTUSD": {"1m": None, "5m": None, "15m": None, "last_fetch_time": 0} 
}

def rsi_calc(close, period=14):
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1/period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, adjust=False).mean()
    return 100 - (100 / (1 + (avg_gain / (avg_loss + 1e-10))))

def get_adx(df, period=14):
    high = df['high']
    low = df['low']
    close = df['close']
    plus_dm = high.diff()
    minus_dm = low.shift(1) - low
    plus_dm = np.where((plus_dm > minus_dm) & (plus_dm > 0), plus_dm, 0.0)
    minus_dm = np.where((minus_dm > plus_dm) & (minus_dm > 0), minus_dm, 0.0)
    plus_dm = pd.Series(plus_dm, index=df.index)
    minus_dm = pd.Series(minus_dm, index=df.index)
    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1/period, adjust=False).mean()
    plus_di = 100 * (plus_dm.ewm(alpha=1/period, adjust=False).mean() / atr)
    minus_di = 100 * (minus_dm.ewm(alpha=1/period, adjust=False).mean() / atr)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di + 1e-10)
    return dx.ewm(alpha=1/period, adjust=False).mean()

# 🔥 SUDHAAR: IPv4 Force aur 2x Auto-Retry add kiya gaya hai
async def async_fetch_candles_df(symbol, timeframe, limit=800, retries=2):
    for attempt in range(retries):
        try:
            end_t = int(time.time())
            multiplier_seconds = 60 if timeframe == "1m" else (300 if timeframe == "5m" else 900)
            url = f"{BASE_URL}/v2/history/candles"
            params = {"symbol": symbol, "resolution": timeframe, "start": end_t - (limit * multiplier_seconds), "end": end_t}
            
            # 🔥 FIX: Render Server par Block/Timeout rokne ke liye
            conn = aiohttp.TCPConnector(family=socket.AF_INET)
            async with aiohttp.ClientSession(connector=conn) as session:
                async with session.get(url, params=params, timeout=8) as res:
                    if res.status == 200:
                        r = await res.json()
                        if "result" in r and r["result"]:
                            df = pd.DataFrame(r["result"]).iloc[::-1].reset_index(drop=True)
                            for col in ["close", "high", "low", "open"]: df[col] = pd.to_numeric(df[col])
                            return df
                    elif res.status == 429: # Rate Limit Hit hone par
                        await asyncio.sleep(1)
                        continue
            return None
        except Exception as e: 
            if attempt < retries - 1: # Error aane par turant crash karne ki bajaye retry karega
                await asyncio.sleep(1.5)
                continue
            print(f"Async Candles fetch error ({symbol} {timeframe}): {e}")
            return None

async def async_get_signal(sym, live_price):
    global CANDLE_CACHE
    current_time = time.time()
    
    needs_refresh = (current_time - CANDLE_CACHE[sym]["last_fetch_time"]) > 60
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
    
    if df_15m is None or df_5m is None or df_1m is None: return None
    if df_15m.empty or df_5m.empty or df_1m.empty: return None
    
    # Live candle update
    df_15m.at[df_15m.index[-1], "close"] = live_price
    df_5m.at[df_5m.index[-1], "close"] = live_price
    last_idx = df_1m.index[-1]
    df_1m.at[last_idx, "close"] = live_price
    if live_price > df_1m.at[last_idx, "high"]: df_1m.at[last_idx, "high"] = live_price
    if live_price < df_1m.at[last_idx, "low"]: df_1m.at[last_idx, "low"] = live_price
    
    df_15m["RSI"] = rsi_calc(df_15m["close"])
    df_5m["RSI"] = rsi_calc(df_5m["close"])
    df_1m["RSI"] = rsi_calc(df_1m["close"])
    
    ma_1m = df_1m["close"].rolling(20).mean()
    stdev_1m = df_1m["close"].rolling(20).std()
    df_1m["BB_up"] = ma_1m + (2 * stdev_1m)
    df_1m["BB_low"] = ma_1m - (2 * stdev_1m)
    df_1m["ADX"] = get_adx(df_1m)
    
    df_15m["BB_mid"] = df_15m["close"].rolling(20).mean()
    df_5m["BB_mid"] = df_5m["close"].rolling(20).mean()
    
    last_closed_candle = df_1m.iloc[-2] 
    high_1m = float(last_closed_candle['high'])
    low_1m = float(last_closed_candle['low'])
    close_1m = float(last_closed_candle['close'])
    
    rsi_15 = df_15m["RSI"].iloc[-2]
    rsi_5 = df_5m["RSI"].iloc[-2]
    rsi_1 = df_1m["RSI"].iloc[-2]
    rsi_1_prev = df_1m["RSI"].iloc[-3]
    bb_up = df_1m["BB_up"].iloc[-2]
    bb_low = df_1m["BB_low"].iloc[-2]
    
    adx_curr = df_1m["ADX"].iloc[-2]
    adx_prev = df_1m["ADX"].iloc[-3]
    bb_mid_15m_curr = df_15m["BB_mid"].iloc[-2]
    bb_mid_15m_prev = df_15m["BB_mid"].iloc[-3]
    bb_mid_5m_curr = df_5m["BB_mid"].iloc[-2]
    bb_mid_5m_prev = df_5m["BB_mid"].iloc[-3]
    
    s_key, side, raw_entry, raw_sl = "", "", 0.0, 0.0
    
    if rsi_15 >= 60 and rsi_5 >= 60 and rsi_1 > 40 and rsi_1 > rsi_1_prev and (20 <= rsi_1_prev <= 43):
        s_key, side, raw_entry, raw_sl = "5-STAR LONG", "buy", float(high_1m), float(df_1m["low"].rolling(15).min().iloc[-2])
        
    elif rsi_15 <= 40 and rsi_5 <= 40 and rsi_1 < 60 and rsi_1 < rsi_1_prev and (57 <= rsi_1_prev <= 80):
        s_key, side, raw_entry, raw_sl = "5-STAR SHORT", "sell", float(low_1m), float(df_1m["high"].rolling(15).max().iloc[-2])
        
    elif rsi_15 > 60 and rsi_5 > 60 and rsi_1_prev <= 60 and rsi_1 > 60 and close_1m > bb_up:
        s_key, side, raw_entry, raw_sl = "5-STAR BUY", "buy", float(high_1m), float(low_1m)
        
    elif rsi_15 < 40 and rsi_5 < 40 and rsi_1_prev >= 40 and rsi_1 < 40 and close_1m < bb_low:
        s_key, side, raw_entry, raw_sl = "5-STAR SELL", "sell", float(low_1m), float(high_1m)
        
    elif rsi_1_prev <= 60 and rsi_1 > 60 and close_1m > bb_up and (10 <= adx_prev <= 40) and (adx_curr > 18) and (adx_curr > adx_prev) and (bb_mid_15m_curr > bb_mid_15m_prev) and (bb_mid_5m_curr > bb_mid_5m_prev):
        s_key, side, raw_entry, raw_sl = "2-STAR BUY", "buy", float(high_1m), float(low_1m)
        
    elif rsi_1_prev >= 40 and rsi_1 < 40 and close_1m < bb_low and (10 <= adx_prev <= 40) and (adx_curr > 18) and (adx_curr > adx_prev) and (bb_mid_15m_curr < bb_mid_15m_prev) and (bb_mid_5m_curr < bb_mid_5m_prev):
        s_key, side, raw_entry, raw_sl = "2-STAR SELL", "sell", float(low_1m), float(high_1m)

    return {
        "s_key": s_key, "side": side, "raw_entry": raw_entry, "raw_sl": raw_sl,
        "rsi_1m": round(df_1m["RSI"].iloc[-1], 2), "rsi_5m": round(df_5m["RSI"].iloc[-1], 2),
        "rsi_15m": round(df_15m["RSI"].iloc[-1], 2), "c_time": df_1m["time"].iloc[-2]
    }
