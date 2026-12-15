# option_order_manager.py
import asyncio
import aiohttp
import json
import time
import hashlib
import hmac
import socket
import requests.packages.urllib3.util.connection as urllib3_cn

# 🔥 Force IPv4 for Options Order Manager too
def allowed_gai_family():
    return socket.AF_INET
urllib3_cn.allowed_gai_family = allowed_gai_family

BASE_URL = "https://api.india.delta.exchange"

class APIRateLimiter:
    def __init__(self, rate, per):
        self.rate = rate           
        self.per = per             
        self.allowance = rate      
        self.last_check = time.monotonic()
        self.lock = asyncio.Lock()

    async def wait(self):
        async with self.lock:
            current = time.monotonic()
            time_passed = current - self.last_check
            self.last_check = current
            self.allowance += time_passed * (self.rate / self.per)
            if self.allowance > self.rate: 
                self.allowance = self.rate
            if self.allowance < 1.0:
                sleep_time = (1.0 - self.allowance) * (self.per / self.rate)
                await asyncio.sleep(sleep_time)
                self.allowance = 0.0
                self.last_check = time.monotonic()
            else: 
                self.allowance -= 1.0

user_limiters = {}
def get_user_limiter(api_key):
    if api_key not in user_limiters:
        user_limiters[api_key] = APIRateLimiter(rate=40, per=1.0)
    return user_limiters[api_key]

def get_signature(method, path, query_string, payload_string, timestamp, api_secret):
    signature_data = method + timestamp + path + query_string + payload_string
    return hmac.new(api_secret.encode('utf-8'), signature_data.encode('utf-8'), hashlib.sha256).hexdigest()

async def async_send_signed_request(session, method, path, api_key, api_secret, payload=None, query="", max_retries=3):
    if not api_key or not api_secret: return {"success": False, "error": "Keys Missing"}
    url = f"{BASE_URL}{path}{query}"
    timeout = aiohttp.ClientTimeout(total=8) 
    limiter = get_user_limiter(api_key)
    
    for attempt in range(max_retries):
        await limiter.wait() 
        timestamp = str(int(time.time()))
        body_string = json.dumps(payload, separators=(',', ':')) if (payload and method in ["POST", "PUT", "DELETE"]) else ""
        signature = get_signature(method, path, query, body_string, timestamp, api_secret)
        headers = {"api-key": api_key, "timestamp": timestamp, "signature": signature, "Content-Type": "application/json"}
        
        try:
            if method == "POST": 
                async with session.post(url, headers=headers, data=body_string, timeout=timeout) as resp: return await resp.json()
            elif method == "PUT": 
                async with session.put(url, headers=headers, data=body_string, timeout=timeout) as resp: return await resp.json()
            elif method == "DELETE": 
                async with session.delete(url, headers=headers, data=body_string, timeout=timeout) as resp: return await resp.json()
            else: 
                async with session.get(url, headers=headers, timeout=timeout) as resp: return await resp.json()
        except Exception as e: 
            return {"success": False, "error": str(e)}

# =====================================================
# 🚀 OPTIONS: PLACE ENTRY ORDER
# =====================================================
async def async_place_option_entry(session, user, option_symbol, size, side, api_key, api_secret, order_type="market_order", limit_price=None):
    if size <= 0: return {"success": False, "user": user, "error": "Size zero"}

    payload = {
        "product_symbol": option_symbol, 
        "size": int(size), 
        "side": side.lower(), 
        "order_type": order_type, 
        "reduce_only": False
    }
    
    if order_type == "limit_order" and limit_price:
        payload["limit_price"] = f"{round(float(limit_price), 2):.2f}"

    res = await async_send_signed_request(session, "POST", "/v2/orders", api_key, api_secret, payload)
    
    if res and res.get("success") is True: 
        return {"success": True, "user": user, "order_id": res["result"].get("id")}
    
    return {"success": False, "user": user, "error": str(res.get("error", res))}

# =====================================================
# 🛡️ OPTIONS: PLACE STOP LOSS
# =====================================================
async def async_place_option_sl(session, user, option_symbol, size, side, sl_premium_price, api_key, api_secret):
    if size <= 0: return {"success": False, "user": user, "error": "Size zero"}
    
    final_sl = f"{round(float(sl_premium_price), 2):.2f}"
    
    payload = {
        "product_symbol": option_symbol, 
        "size": int(size), 
        "side": side.lower(), 
        "order_type": "limit_order",          
        "limit_price": final_sl,              
        "stop_order_type": "stop_loss_order", 
        "stop_price": final_sl, 
        "reduce_only": True
    }
    res = await async_send_signed_request(session, "POST", "/v2/orders", api_key, api_secret, payload)
    if res and res.get("success") is True: return {"success": True, "user": user, "order_id": res["result"].get("id")}
    return {"success": False, "user": user, "error": str(res.get("error", res))}


# =====================================================
# 🎯 OPTIONS: PLACE TARGET (TAKE PROFIT)
# =====================================================
async def async_place_option_target(session, user, option_symbol, size, side, target_premium, api_key, api_secret):
    if size <= 0: return {"success": False, "user": user, "error": "Size zero"}
    
    final_price = f"{round(float(target_premium), 2):.2f}"
    
    payload = {
        "product_symbol": option_symbol, 
        "size": int(size), 
        "side": side.lower(), 
        "order_type": "limit_order",
        "limit_price": final_price, 
        "reduce_only": True
    }
    
    res = await async_send_signed_request(session, "POST", "/v2/orders", api_key, api_secret, payload)
    if res and res.get("success") is True: return {"success": True, "user": user, "order_id": res["result"].get("id")}
    return {"success": False, "user": user, "error": str(res.get("error", res))}

# =====================================================
# ❌ OPTIONS: CANCEL ORDER
# =====================================================
async def async_cancel_option_order(session, user, order_id, option_symbol, api_key, api_secret):
    if not order_id: return {"success": False, "user": user, "error": "No ID"}
    payload = {"product_symbol": option_symbol, "id": int(order_id)}
    res = await async_send_signed_request(session, "DELETE", "/v2/orders", api_key, api_secret, payload)
    return {"success": res.get("success", False), "user": user}

# =====================================================
# 🔍 OPTIONS: GET OPEN POSITION QTY
# =====================================================
async def async_get_option_position_qty(session, option_symbol, api_key, api_secret):
    try:
        res = await async_send_signed_request(session, "GET", "/v2/positions/margined", api_key, api_secret)
        if isinstance(res, dict) and res.get("success"):
            positions = res.get("result")
            if isinstance(positions, list):
                for pos in positions:
                    if pos.get("product_symbol") == option_symbol:
                        return abs(int(float(pos.get("size", 0))))
                return 0
        return None
    except Exception: 
        return None
