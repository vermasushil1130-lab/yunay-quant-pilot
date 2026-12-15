# order_manager.py
import asyncio
import aiohttp
import json
import time
import hashlib
import hmac
import requests
import random 
import socket
import requests.packages.urllib3.util.connection as urllib3_cn

# Force IPv4 connection to avoid routing issues on servers
def allowed_gai_family():
    return socket.AF_INET
urllib3_cn.allowed_gai_family = allowed_gai_family

BASE_URL = "https://api.india.delta.exchange"

# =====================================================
# 🛡️ API RATE LIMITER & SECURITY
# =====================================================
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
                # 🔥 Jitter added for smoother API requests
                await asyncio.sleep(sleep_time + random.uniform(0.01, 0.05))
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

def get_ws_signature(api_secret, timestamp):
    signature_data = "GET" + timestamp + "/live"
    return hmac.new(api_secret.encode('utf-8'), signature_data.encode('utf-8'), hashlib.sha256).hexdigest()

# =====================================================
# 🚀 ASYNCHRONOUS API REQUEST HANDLER
# =====================================================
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
                async with session.post(url, headers=headers, data=body_string, timeout=timeout) as resp: 
                    result = await resp.json()
            elif method == "PUT": 
                async with session.put(url, headers=headers, data=body_string, timeout=timeout) as resp: 
                    result = await resp.json()
            elif method == "DELETE": 
                async with session.delete(url, headers=headers, data=body_string, timeout=timeout) as resp: 
                    result = await resp.json()
            else: 
                async with session.get(url, headers=headers, timeout=timeout) as resp: 
                    result = await resp.json()
            
            if isinstance(result, dict) and not result.get("success") and "rate limit" in str(result.get("error", "")).lower():
                await asyncio.sleep(0.5 * (attempt + 1) + random.uniform(0.1, 0.5))
                continue
                
            return result
        except asyncio.TimeoutError:
             if attempt < max_retries - 1: 
                 await asyncio.sleep(0.5 * (attempt + 1) + random.uniform(0.1, 0.3)) 
             else: 
                 return {"success": False, "error": "Timeout Error after retries"}
        except Exception as e: 
            return {"success": False, "error": f"Network Error: {str(e)}"}

# =====================================================
# 📈 ASYNC ORDER EXECUTION FUNCTIONS (FUTURES/SPOT)
# =====================================================
async def queued_order_worker(session, user_data, payload, order_queue_limiter):
    async with order_queue_limiter:
        try:
            res = await async_send_signed_request(
                session, "POST", "/v2/orders", 
                user_data['api_key'], user_data['api_secret'], payload
            )
            return user_data, res
        except Exception as e:
            return user_data, {"success": False, "error": str(e)}

async def async_place_breakout_entry_order(session, user, symbol, size, side, trigger_price, api_key, api_secret):
    if size <= 0: return {"success": False, "user": user, "error": "Size zero"}
    final_stop = str(round(float(trigger_price) * 2) / 2) if "BTCUSD" in symbol else str(round(float(trigger_price) * 20) / 20)

    payload = {
        "product_symbol": symbol, "size": int(size), "side": side.lower(), 
        "order_type": "market_order", "stop_order_type": "stop_loss_order", 
        "stop_price": final_stop, "reduce_only": False
    }
    
    res = await async_send_signed_request(session, "POST", "/v2/orders", api_key, api_secret, payload)
    if res and res.get("success") is True: return {"success": True, "user": user, "order_id": res["result"].get("id")}
    
    err_msg = str(res.get("error", "")) if isinstance(res, dict) else str(res)
    if "immediate_execution_stop_order" in err_msg.lower():
        # Prevent huge slippage loss if price already breached
        return {"success": False, "user": user, "error": "Price Already Breached (Order skipped to prevent massive slippage loss)"}
        
    return {"success": False, "user": user, "error": err_msg}

async def async_place_stop_loss(session, user, symbol, size, side, sl_price, api_key, api_secret, is_paper=False):
    if is_paper: return {"success": True, "user": user, "order_id": f"PAPER_SL_{int(time.time()*1000)}"}
    if size <= 0: return {"success": False, "user": user, "error": "Size zero"}
    final_sl = str(round(float(sl_price) * 2) / 2) if "BTCUSD" in symbol else str(round(float(sl_price) * 20) / 20)
    
    payload = {
        "product_symbol": symbol, "size": int(size), "side": side.lower(), 
        "order_type": "market_order", "stop_order_type": "stop_loss_order", 
        "stop_price": final_sl, "reduce_only": True
    }
    res = await async_send_signed_request(session, "POST", "/v2/orders", api_key, api_secret, payload)
    if res and res.get("success") is True: return {"success": True, "user": user, "order_id": res["result"].get("id")}
    return {"success": False, "user": user, "error": str(res.get("error", res))}

async def async_amend_order(session, user, order_id, symbol, size, new_price, api_key, api_secret, is_paper=False, is_sl=True):
    if is_paper or str(order_id).startswith("PAPER_"): return {"success": True, "user": user, "order_id": order_id}
    if not order_id: return {"success": False, "user": user, "error": "No Order ID"}
    if size <= 0: return {"success": False, "user": user, "error": "Size zero"}
    final_price = str(round(float(new_price) * 2) / 2) if "BTCUSD" in symbol else str(round(float(new_price) * 20) / 20)
    
    payload = {"id": int(order_id), "product_symbol": symbol, "size": int(size)}
    if is_sl: payload["stop_price"] = final_price
    else: payload["limit_price"] = final_price
        
    res = await async_send_signed_request(session, "PUT", "/v2/orders", api_key, api_secret, payload)
    if res and res.get("success") is True: return {"success": True, "user": user, "order_id": res["result"].get("id")}
    return {"success": False, "user": user, "error": str(res.get("error", res))}

async def async_place_limit_profit_target(session, user, symbol, size, side, price, api_key, api_secret, is_paper=False):
    if is_paper: return {"success": True, "user": user, "order_id": f"PAPER_TP_{int(time.time()*1000)}"}
    if size <= 0: return {"success": False, "user": user, "error": "Size zero"}
    final_price = str(round(float(price) * 2) / 2) if "BTCUSD" in symbol else str(round(float(price) * 20) / 20)
    
    payload = {
        "product_symbol": symbol, "size": int(size), "side": side.lower(), 
        "order_type": "limit_order", "limit_price": final_price, "reduce_only": True
    }
    res = await async_send_signed_request(session, "POST", "/v2/orders", api_key, api_secret, payload)
    if res and res.get("success") is True: return {"success": True, "user": user, "order_id": res["result"].get("id")}
    return {"success": False, "user": user, "error": str(res.get("error", res))}

async def async_cancel_order(session, user, order_id, symbol, api_key, api_secret, is_paper=False):
    if is_paper or str(order_id).startswith("PAPER_"): return {"success": True, "user": user}
    if not order_id: return {"success": False, "user": user, "error": "No ID"}
    payload = {"product_symbol": symbol, "id": int(order_id)}
    res = await async_send_signed_request(session, "DELETE", "/v2/orders", api_key, api_secret, payload)
    return {"success": res.get("success", False), "user": user}

async def async_get_open_position_qty(session, symbol, api_key, api_secret):
    try:
        res = await async_send_signed_request(session, "GET", "/v2/positions/margined", api_key, api_secret)
        if isinstance(res, dict) and res.get("success") and "result" in res and res["result"] is not None:
            for pos in res["result"]:
                if pos.get("product_symbol") == symbol: return abs(int(float(pos.get("size", 0))))
            return 0
        return None
    except Exception: return None

# =====================================================
# 🚨 SYNCHRONOUS FUNCTIONS (EMERGENCY / KILL SWITCH)
# =====================================================
def send_signed_request_sync(method, path, api_key, api_secret, payload=None, query="", max_retries=3):
    url = f"{BASE_URL}{path}{query}"
    for attempt in range(max_retries): 
        timestamp = str(int(time.time()))
        body_string = json.dumps(payload, separators=(',', ':')) if (payload and method in ["POST", "PUT", "DELETE"]) else ""
        signature = get_signature(method, path, query, body_string, timestamp, api_secret)
        headers = {"api-key": api_key, "timestamp": timestamp, "signature": signature, "Content-Type": "application/json"}
        try:
            if method == "POST": r = requests.post(url, headers=headers, data=body_string, timeout=8)
            elif method == "DELETE": r = requests.delete(url, headers=headers, data=body_string, timeout=8)
            else: r = requests.get(url, headers=headers, params=payload, timeout=8)
            
            result = r.json()
            if isinstance(result, dict) and not result.get("success") and "rate limit" in str(result.get("error", "")).lower():
                time.sleep(0.5 * (attempt + 1))
                continue
            return result
        except requests.exceptions.Timeout:
            if attempt < max_retries - 1: time.sleep(0.5 * (attempt + 1))
        except Exception as e: 
            return {"success": False, "error": str(e)}
    return {"success": False, "error": "Request failed after retries due to timeout."}

def cancel_all_orders_for_symbol(symbol, api_key, api_secret):
    send_signed_request_sync("DELETE", "/v2/orders/all", api_key, api_secret, {"product_symbol": symbol})

def get_open_position_qty_sync(symbol, api_key, api_secret):
    try:
        res = send_signed_request_sync("GET", "/v2/positions/margined", api_key, api_secret)
        if isinstance(res, dict) and res.get("success") and "result" in res and res["result"] is not None:
            for pos in res["result"]:
                if pos.get("product_symbol") == symbol: return abs(int(float(pos.get("size", 0))))
            return 0
        return None 
    except Exception: return None

def close_position_market(symbol, api_key, api_secret, add_log=None):
    try:
        qty = get_open_position_qty_sync(symbol, api_key, api_secret)
        if qty is not None and qty > 0:
            res = send_signed_request_sync("GET", "/v2/positions/margined", api_key, api_secret)
            side = "sell"
            if res and res.get("success") and "result" in res:
                for pos in res["result"]:
                    if pos.get("product_symbol") == symbol: side = "sell" if pos.get("side") == "long" else "buy"
            payload = {"product_symbol": symbol, "size": int(qty), "side": side, "order_type": "market_order", "reduce_only": True}
            send_signed_request_sync("POST", "/v2/orders", api_key, api_secret, payload)
    except Exception as e: 
        if add_log: add_log(f"Failed to close position for {symbol}: {str(e)}", type_icon="⚠️", color="#ef4444")
