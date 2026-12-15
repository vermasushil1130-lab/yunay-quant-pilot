# ai_agent.py
import asyncio
import time
import os
import json
import aiohttp
import random
import requests

AUTOPSY_CACHE = {}
DEFAULT_SYS_KEY = "AIzaSyCrSApXeQvkK2KvlvGXvodErJZZ5RU_Qhk"

# 🔥 MULTI-PROVIDER AI FALLBACK CASCADE (Gemini -> Groq -> OpenRouter)
def call_ai_with_fallback(gemini_api_key, prompt):
    # 1. PRIMARY: Gemini API
    if gemini_api_key and len(gemini_api_key) > 10:
        try:
            url = f"https://generativelanguage.googleapis.com/v1/models/gemini-1.5-flash:generateContent?key={gemini_api_key}"
            headers = {"Content-Type": "application/json"}
            payload = {"contents": [{"parts": [{"text": prompt}]}]}
            res = requests.post(url, headers=headers, json=payload, timeout=12)
            if res.status_code == 200:
                data = res.json()
                return data["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            print(f"⚠️ Gemini Failed, falling back to Groq: {e}")

    # 2. SECONDARY: Groq API
    groq_key = os.getenv("GROQ_API_KEY", "")
    if groq_key:
        try:
            url = "https://api.groq.com/openai/v1/chat/completions"
            headers = {"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"}
            payload = {
                "model": "llama-3.3-70b-versatile",
                "messages": [{"role": "user", "content": prompt}]
            }
            res = requests.post(url, headers=headers, json=payload, timeout=12)
            if res.status_code == 200:
                data = res.json()
                return data["choices"][0]["message"]["content"]
        except Exception as e:
            print(f"⚠️ Groq Failed, falling back to OpenRouter: {e}")

    # 3. THIRD: OpenRouter API (Aapki di gayi key yahan direct embedded hai)
    openrouter_key = os.getenv("OPENROUTER_API_KEY", "")
    try:
        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {openrouter_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://yunaycrypto.local", # Optional for OpenRouter rankings
            "X-Title": "Yunay Crypto Bot"
        }
        payload = {
            "model": "deepseek/deepseek-chat", # Ya aap deepseek/deepseek-r1 ya google/gemini-flash-1.5 use kar sakte hain
            "messages": [{"role": "user", "content": prompt}]
        }
        res = requests.post(url, headers=headers, json=payload, timeout=15)
        if res.status_code == 200:
            data = res.json()
            return data["choices"][0]["message"]["content"]
        else:
            raise Exception(f"OpenRouter Error {res.status_code}: {res.text}")
    except Exception as e:
        raise Exception(f"All AI providers failed. Last error: {e}")

async def fetch_live_crypto_news():
    url = "https://min-api.cryptocompare.com/data/v2/news/?lang=EN"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=10) as response:
                if response.status == 200:
                    data = await response.json()
                    news_items = data.get("Data", [])[:5] 
                    return ". ".join([item.get("title", "") for item in news_items])
    except Exception as e:
        print(f"News fetch error: {e}")
    return "Market is trading normally with average volatility."

async def fetch_derivative_metrics():
    url = "https://api.delta.exchange/v2/tickers"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=10) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get("success"):
                        btc_data = next((item for item in data["result"] if item["symbol"] == "BTCUSD"), {})
                        return f"BTC 24h Volume: {btc_data.get('volume', 'N/A')}, OI: {btc_data.get('open_interest', 'N/A')}"
    except Exception:
        pass
    return "Derivative metrics normal."

# 🔄 BACKGROUND SENTIMENT WORKER (Uses Fallback System)
async def sentiment_analysis_worker(mem, log_callback):
    while True:
        try:
            live_news = await fetch_live_crypto_news()
            derivatives = await fetch_derivative_metrics()

            prompt = f"""
            You are a crypto sentiment analyzer. Analyze current market sentiment based on:
            1. Real-time news: {live_news}
            2. Derivative Metrics: {derivatives}
            Output JSON with strictly three keys: 
            'score' (-100 extreme bearish to 100 extreme bullish), 
            'outlook' ('BULLISH', 'BEARISH', 'NEUTRAL'), 
            'reasoning' (2 sentences explaining exactly why in casual Hinglish/Hindi-English mix).
            """
            
            def run_json_call():
                raw_text = call_ai_with_fallback(DEFAULT_SYS_KEY, prompt)
                cleaned = raw_text.replace("```json", "").replace("```", "").strip()
                return cleaned

            text_response = await asyncio.to_thread(run_json_call)
            result = json.loads(text_response)
            
            async with mem.lock:
                mem.ai_sentiment = {
                    "score": int(result.get("score", 0)),
                    "outlook": result.get("outlook", "NEUTRAL"),
                    "reasoning": result.get("reasoning", "Analyzing..."),
                    "news": live_news,
                    "last_updated": time.time()
                }
            
            await log_callback(f"📊 Live AI Sentiment: {result.get('outlook')} (Score: {result.get('score')}) | Fallback Cascade Active!", target_user="ALL", type_icon="🧠", color="#38bdf8")
        except Exception as ec:
            pass 
        await asyncio.sleep(1800)

# 🔄 POST TRADE AUTOPSY (Uses Fallback System)
async def run_post_trade_autopsy(sym, trade, live_price, pnl, mem, log_callback, user, custom_api_key=""):
    global AUTOPSY_CACHE
    
    is_owner = user and user.lower() == "yunay"
    api_key = custom_api_key if (custom_api_key and len(custom_api_key) > 10) else DEFAULT_SYS_KEY
    
    result_type = "PROFIT" if pnl > 0 else "LOSS"
    cache_key = f"{sym}_{trade.get('strategy')}_{result_type}"
    
    if cache_key in AUTOPSY_CACHE:
        last_time, cached_reason = AUTOPSY_CACHE[cache_key]
        if time.time() - last_time < 120:
            return
            
    await asyncio.sleep(random.uniform(1.0, 3.0))

    try:
        async with mem.lock:
            news = mem.ai_sentiment.get("news", "No news")
            ai_score = mem.ai_sentiment.get("score", 0)

        prompt = f"""
        You are a Trading AI Assistant. A user just closed a trade.
        Asset: {sym}
        Strategy Used: {trade.get('strategy')}
        Side: {trade.get('side').upper()}
        Entry Price: ${trade.get('entry_price')}
        Exit Price: ${live_price}
        PnL: ${pnl} ({result_type})
        Current AI Sentiment Score: {ai_score}
        Recent News: {news}

        Provide a 2-sentence 'Post-Trade Autopsy' explaining WHY this trade might have hit {result_type}. 
        Write the response entirely in casual Hinglish. Keep it insightful.
        """
        
        def run_text_call():
            return call_ai_with_fallback(api_key, prompt)

        autopsy_text = await asyncio.to_thread(run_text_call)
        clean_text = autopsy_text.replace("\n", " ").strip()
        
        AUTOPSY_CACHE[cache_key] = (time.time(), clean_text)
        await log_callback(f"📊 AI Autopsy [{sym}]: {clean_text}", target_user=user, type_icon="💡", color="#a855f7")
    except Exception as e:
        pass
