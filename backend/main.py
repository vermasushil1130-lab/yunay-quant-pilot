# main.py
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware 
from pydantic import BaseModel
from contextlib import asynccontextmanager
import requests
import re
import os
import asyncio
import json

from ai_agent import sentiment_analysis_worker, call_ai_with_fallback  

from datetime import datetime, timedelta
import time 
import base64
import logging 
from typing import Optional 
from sqlalchemy import func

try:
    from option_trade_engine import option_core_execution_engine
except ImportError:
    option_core_execution_engine = None

logging.getLogger("uvicorn.access").setLevel(logging.WARNING)

from components import (
    GlobalEngineMemory, load_users, save_users, update_user_db_safe, 
    add_log, decode_key, encode_key, User, TradeHistory, SessionLocal,
    ALL_STRATEGIES_UI, DEFAULT_STRATEGY_SWITCHES,
    hash_password, generate_session_token
)
from trade_engine import core_execution_engine, cancel_all_orders_for_symbol, close_position_market
from options_engine import option_chain_worker

try:
    from quant_pilot.main import app as qp_app, lifespan as qp_lifespan
except Exception as _qp_err:
    print(f"⚠️ Quant Pilot backend not loaded: {_qp_err}")
    qp_app = None
    qp_lifespan = None


mem = GlobalEngineMemory()
detected_broker_ip = {"ip": "Fetching..."}

class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        for connection in self.active_connections:
            try: await connection.send_json(message)
            except Exception: pass

ws_manager = ConnectionManager()
ws_update_event = asyncio.Event()

# 🔥 SMART MULTI-COIN AUTO-TOGGLER (6 MASTER SWITCHES) 🔥
async def smart_auto_scenario_worker(shared_mem, log_cb):
    await asyncio.sleep(10)
    last_state_str = ""

    while True:
        try:
            async with shared_mem.lock:
                curr_scenarios = shared_mem.current_market_scenario.copy()
                users_copy = shared_mem.users_db.copy()

            active_scenario_map = {}
            log_parts = []
            
            for coin_pair, scen_num in curr_scenarios.items():
                coin_name = coin_pair.replace("USD", "")
                
                ui_scen = 1
                if scen_num in [2, 4]: ui_scen = 2     
                elif scen_num in [3, 5]: ui_scen = 3   
                elif scen_num == 7: ui_scen = 4        
                elif scen_num == 6: ui_scen = 5        
                elif scen_num in [8, 9]: ui_scen = 6   
                
                scen_key = f"SCENARIO_{ui_scen}"
                if scen_key not in active_scenario_map:
                    active_scenario_map[scen_key] = []
                active_scenario_map[scen_key].append(coin_name)
                
                scen_name = ["Neutral", "Slight Bearish", "Slight Bullish", "Bull Run", "Blood Bath", "Both Side Risky"][ui_scen-1]
                log_parts.append(f"{coin_name} ({scen_name})")

            current_state_str = " | ".join(sorted(log_parts))

            if current_state_str != last_state_str and current_state_str != "":
                last_state_str = current_state_str
                await log_cb(f"🤖 Smart Toggler: {current_state_str} - Toggles Auto-Updated!", target_user="ALL", type_icon="🔄", color="#a855f7")

                for user_key, u_data in users_copy.items():
                    if u_data.get("subscription_plan") in ["ADVANCED", "VIP", "COMMISSION", "OWNER"]:
                        current_switches = dict(u_data.get("strategy_switches", {}))

                        for i in range(1, 7):
                            current_switches[f"SCENARIO_{i}"] = False

                        for active_scen in active_scenario_map.keys():
                            current_switches[active_scen] = True
                            
                        async with shared_mem.lock:
                            if user_key in shared_mem.users_db:
                                shared_mem.users_db[user_key]["strategy_switches"] = current_switches
                        await asyncio.to_thread(update_user_db_safe, user_key, {"strategy_switches": current_switches})

        except Exception as e:
            pass

        await asyncio.sleep(5)

async def ws_broadcaster():
    while True:
        await ws_update_event.wait()
        ws_update_event.clear()
        
        async with mem.lock:
            payload = {
                "tickers": {k: dict(v) for k, v in list(mem.ticker_feeds.items())},
                "active_trades": {sym: {u: list(trades) for u, trades in list(u_trades.items())} for sym, u_trades in list(mem.active_trades.items())},
                "setups": {k: dict(v) for k, v in list(mem.last_triggered_setup_info.items())},
                "logs": list(mem.last_terminal_logs)[:60]
            }
        
        await ws_manager.broadcast(payload)
        await asyncio.sleep(1.0)

async def log_callback(msg, target_user="ALL", type_icon="🚀", color="#ffff00"):
    await add_log(mem, msg, target_user, type_icon, color)
    current_time = datetime.now().strftime("%H:%M:%S")
    print(f"[{current_time}] {type_icon} [USER: {target_user}] -> {msg}")
    
    if "client_ip" in str(msg):
        match = re.search(r"'client_ip':\s*'([\d.]+)'", str(msg))
        if match: detected_broker_ip["ip"] = match.group(1)
        
    ws_update_event.set()

@asynccontextmanager
async def lifespan(app: FastAPI):
    all_u = await asyncio.to_thread(load_users) 
    async with mem.lock:
        for u_name, u_data in list(all_u.items()): 
            mem.users_db[u_name] = u_data
            
    print("✅ Users Loaded. Starting Algorithmic Core Trade Engine & Options Engine...")
    
    asyncio.create_task(core_execution_engine(mem, log_callback, decode_key))
    asyncio.create_task(option_chain_worker(mem, log_callback))
    
    if option_core_execution_engine:
        asyncio.create_task(option_core_execution_engine(mem, log_callback, decode_key))
        
    asyncio.create_task(sentiment_analysis_worker(mem, log_callback))  
    
    asyncio.create_task(smart_auto_scenario_worker(mem, log_callback))
    asyncio.create_task(ws_broadcaster())
    
    if qp_lifespan is not None and qp_app is not None:
        async with qp_lifespan(qp_app):
            print("✅ Quant Pilot 7-Agent Desk mounted at /qp")
            yield
    else:
        yield
    print("🛑 API & Engine Shutting Down...")

app = FastAPI(lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=500) 

ALLOWED_ORIGINS = [
    o.strip() for o in os.getenv(
        "CORS_ORIGINS",
        "https://yunayverma.vercel.app,http://localhost:5173,http://127.0.0.1:5173,https://localhost,http://localhost,capacitor://localhost"
    ).split(",") if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if qp_app is not None:
    app.mount("/qp", qp_app)


def find_matched_user_key(username: str) -> Optional[str]:
    if not username: return None
    for k in mem.users_db.keys():
        if k.lower() == username.strip().lower():
            return k
    return None

def verify_user_token(target_user: str, x_auth_token: Optional[str]):
    matched = find_matched_user_key(target_user)
    stored = mem.users_db.get(matched, {}).get("session_token", "") if matched else ""
    if not stored or not x_auth_token or x_auth_token != stored:
        raise HTTPException(status_code=401, detail="Invalid or missing session token.")

def verify_admin_token(x_admin_token: Optional[str]):
    owner_user = find_matched_user_key("yunay")
    stored = mem.users_db.get(owner_user, {}).get("session_token", "") if owner_user else ""
    if not stored or not x_admin_token or x_admin_token != stored:
        raise HTTPException(status_code=401, detail="Admin authorization required.")

@app.get("/")
def read_root():
    return {"message": "Algo Backend is running perfectly!"}

@app.head("/")
def head_root():
    return {}

class AuthModel(BaseModel):
    username: str
    password: str

class ActionModel(BaseModel):
    data: dict

class ChatModel(BaseModel):
    message: str
    user: str

class PlanUpdateModel(BaseModel):
    subscription_plan: str

class StatusUpdateModel(BaseModel):
    trade_allow: bool

@app.post("/api/chat")
async def chat_with_yunay(payload: ChatModel):
    user = payload.user
    user_msg = payload.message
    
    async with mem.lock:
        matched_user = find_matched_user_key(user)
        u_data = mem.users_db.get(matched_user, {}) if matched_user else {}
        
        user_gemini_key = decode_key(u_data.get("gemini_api_key", ""))
        is_owner = matched_user and matched_user.lower() == "yunay"
        
        if is_owner:
            api_key = user_gemini_key if (user_gemini_key and len(user_gemini_key) > 10) else os.getenv("GEMINI_API_KEY", "")
        else:
            api_key = user_gemini_key if (user_gemini_key and len(user_gemini_key) > 10) else ""
        
        ltp_btc = mem.ticker_feeds.get("BTCUSD", {}).get("ltp", 0.0)
        ltp_eth = mem.ticker_feeds.get("ETHUSD", {}).get("ltp", 0.0)
        ltp_xaut = mem.ticker_feeds.get("XAUTUSD", {}).get("ltp", 0.0)
        sentiment = mem.ai_sentiment.get("outlook", "NEUTRAL")
        score = mem.ai_sentiment.get("score", 0)
        is_paper = u_data.get("is_paper_trading", False)
        pnl = u_data.get("paper_realized_pnl", 0) if is_paper else u_data.get("total_realized_pnl", 0)
        is_running = u_data.get("is_running", False)
        
    prompt = f"""
    SYSTEM INSTRUCTION: You are 'Yunay AI Copilot', an elite algorithmic crypto trading assistant. 
    You are directly talking to the user '{user}'. Respond conversationally, use emojis, and keep it short. Reply in Hinglish/Hindi.

    [MARKET CONTEXT]
    BTC: ${ltp_btc}, ETH: ${ltp_eth}, XAUT: ${ltp_xaut}
    AI Sentiment: {sentiment} (Score: {score})
    Bot Status: {'RUNNING' if is_running else 'STOPPED'}
    Today PnL: ${pnl}

    USER MESSAGE: {user_msg}
    """
    
    try:
        reply = await asyncio.to_thread(call_ai_with_fallback, api_key, prompt)
        return {"success": True, "reply": reply}
    except Exception as e:
        msg_lower = user_msg.lower()
        if "pnl" in msg_lower or "profit" in msg_lower or "loss" in msg_lower:
            reply = f"📊 Boss, aaj ka aapka total realized PnL **${pnl:.2f}** chal raha hai! Mode: {'Paper Trading 🧪' if is_paper else 'Live Account 🚀'}."
        elif "btc" in msg_lower or "bitcoin" in msg_lower:
            reply = f"🪙 BTC ka live price **${ltp_btc:,.2f}** hai. Market sentiment abhi **{sentiment}** (Score: {score}) chal raha hai!"
        elif "status" in msg_lower or "bot" in msg_lower or "scanner" in msg_lower:
            reply = f"🤖 Scanner Status: {'RUNNING 🟢' if is_running else 'STOPPED 🔴'} | Sabhi active symbols allow list ke mutabiq scan ho rahe hain!"
        elif "hello" in msg_lower or "hi" in msg_lower or "hy" in msg_lower:
            reply = f"👋 Hello {user}! Main Yunay Copilot hoon. BTC: ${ltp_btc:,.2f} par trade kar raha hai. Bતાવ aaj kya madad karoon? 🚀"
        else:
            reply = f"🚀 Bhai, market live hai! BTC: ${ltp_btc:,.2f} | Sentiment: {sentiment} ({score}). Terminal mast chal raha hai!"

        return {"success": True, "reply": reply}

@app.websocket("/api/ws-chart")
async def websocket_chart_endpoint(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        async with mem.lock:
            payload = {
                "tickers": {k: dict(v) for k, v in list(mem.ticker_feeds.items())},
                "active_trades": {sym: {u: list(trades) for u, trades in list(u_trades.items())} for sym, u_trades in list(mem.active_trades.items())},
                "setups": {k: dict(v) for k, v in list(mem.last_triggered_setup_info.items())},
                "logs": list(mem.last_terminal_logs)[:60]
            }
        await websocket.send_json(payload)

        while True:
            await websocket.receive_text() 
            
    except WebSocketDisconnect: 
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)

@app.get("/api/server-ip")
async def get_ip():
    if detected_broker_ip["ip"] != "Fetching...": 
        return {"ip": detected_broker_ip["ip"]}
    
    def fetch_public_ip():
        ip_resolvers = ["https://api.ipify.org", "https://ifconfig.me/ip", "https://icanhazip.com"]
        for url in ip_resolvers:
            try:
                res = requests.get(url, timeout=3)
                if res.status_code == 200:
                    clean_ip = res.text.strip()
                    if clean_ip: return clean_ip
            except Exception: 
                continue
        return "Offline"

    public_ip = await asyncio.to_thread(fetch_public_ip)
    return {"ip": public_ip}

@app.get("/api/dashboard-data")
async def get_dashboard(user: Optional[str] = None):
    try:
        if mem.lock.locked():
            return {
                "tickers": {k: dict(v) for k, v in list(mem.ticker_feeds.items())},
                "setups": {k: dict(v) for k, v in list(mem.last_triggered_setup_info.items())},
                "users": {u: dict(d) for u, d in mem.users_db.items()} if mem.users_db else {},
                "logs": list(mem.last_terminal_logs),
                "options": mem.option_chain_data,
                "ai_sentiment": mem.ai_sentiment  
            }
        
        async with mem.lock:
            if not mem.users_db:
                all_u = await asyncio.to_thread(load_users)
                for u_name, u_data in all_u.items():
                    mem.users_db[u_name] = u_data

            users_for_frontend = {}
            for u_name, u_data in mem.users_db.items():
                frontend_user = dict(u_data)
                
                if user and u_name.lower() == user.strip().lower():
                    frontend_user["api_key"] = decode_key(frontend_user.get("api_key", ""))
                    frontend_user["api_secret"] = decode_key(frontend_user.get("api_secret", ""))
                    frontend_user["gemini_api_key"] = decode_key(frontend_user.get("gemini_api_key", ""))
                else:
                    frontend_user["api_key"] = "ENCRYPTED_FOR_SECURITY"
                    frontend_user["api_secret"] = "ENCRYPTED_FOR_SECURITY"
                    frontend_user["gemini_api_key"] = "ENCRYPTED_FOR_SECURITY"
                    
                users_for_frontend[u_name] = frontend_user

            return {
                "tickers": {k: dict(v) for k, v in list(mem.ticker_feeds.items())},
                "setups": {k: dict(v) for k, v in list(mem.last_triggered_setup_info.items())},
                "users": users_for_frontend,
                "logs": list(mem.last_terminal_logs),
                "options": mem.option_chain_data,
                "ai_sentiment": mem.ai_sentiment  
            }
    except Exception as e:
        return {
            "tickers": {},
            "setups": {},
            "users": {},
            "options": {},
            "ai_sentiment": mem.ai_sentiment,
            "logs": [{"timestamp": "00:00:00", "user": "ALL", "msg": f"⚠️ Server Recovery Mode: {str(e)}", "color": "#ef4444"}]
        }

@app.get("/api/options-data")
async def get_options_data():
    if mem.lock.locked():
        return {"options": mem.option_chain_data}
    async with mem.lock:
        return {"options": mem.option_chain_data}

@app.get("/api/strategy-config")
async def get_strategy_config():
    return {"strategies": ALL_STRATEGIES_UI}

@app.post("/api/login")
async def login(creds: AuthModel):
    db = await asyncio.to_thread(load_users)
    input_user = creds.username.strip()
    input_pass = creds.password.strip()

    matched_user = None
    for db_u in db.keys():
        if db_u.lower() == input_user.lower():
            matched_user = db_u
            break

    if matched_user:
        db_pass = db[matched_user].get("password", "")
        is_valid = (db_pass == hash_password(input_pass)) or (db_pass == input_pass)

        if is_valid:
            if not db[matched_user].get("active", False) and matched_user.lower() != "yunay":
                return {"success": False, "msg": "Account Pending Approval!"}

            updates = {}
            if db_pass != hash_password(input_pass):
                updates["password"] = hash_password(input_pass)

            new_token = generate_session_token()
            updates["session_token"] = new_token

            await asyncio.to_thread(update_user_db_safe, matched_user, updates)
            async with mem.lock:
                if matched_user in mem.users_db:
                    mem.users_db[matched_user].update(updates)

            return {
                "success": True,
                "msg": "Login successful",
                "token": new_token,
                "username": matched_user,
            }

    return {"success": False, "msg": "Invalid Username or Password"}

@app.post("/api/register")
async def register(creds: AuthModel):
    db = await asyncio.to_thread(load_users)
    u = creds.username.strip()
    for existing_u in db.keys():
        if existing_u.lower() == u.lower():
            return {"success": False, "msg": "Username already exists."}
    
    expiry_date = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")

    db[u] = {
        "password": hash_password(creds.password), "api_key": "", "api_secret": "", "gemini_api_key": "",
        "btc_qty": 4, "eth_qty": 4, "xaut_qty": 1,
        "btc_opt_base_qty": 1.0, "btc_opt_avg_qty": 2.0, "eth_opt_base_qty": 1.0, "eth_opt_avg_qty": 2.0, "xaut_opt_base_qty": 1.0, "xaut_opt_avg_qty": 2.0,
        "risk_mode": False, "risk_value": 1000.0, 
        "is_paper_trading": False, "paper_realized_pnl": 0.0,
        "active": True, "is_running": False,
        "session_token": "", "symbol_switches": {"BTCUSD": True, "ETHUSD": True},
        "strategy_switches": DEFAULT_STRATEGY_SWITCHES,
        "selected_expiry": {}, 
        "subscription_plan": "FREE",
        "subscription_expiry": expiry_date,
        "payment_status": "TRIAL_ACTIVE",
        "telegram_chat_id": "",
        "trade_allow": True,
        "total_realized_pnl": 0.0,
        "pending_commission": 0.0,
        "fcm_token": ""
    }
    await asyncio.to_thread(save_users, db)
    async with mem.lock: mem.users_db[u] = db[u]
    return {"success": True, "msg": f"Registered! Basic Trial valid till {expiry_date}."}

@app.post("/api/update-client-plan/{user}")
async def update_client_plan(user: str, payload: PlanUpdateModel, x_admin_token: Optional[str] = Header(None)):
    verify_admin_token(x_admin_token)
    matched_user = find_matched_user_key(user)
    if matched_user:
        async with mem.lock:
            clean_plan = payload.subscription_plan.upper()
            mem.users_db[matched_user]["subscription_plan"] = clean_plan
            updates = {"subscription_plan": clean_plan}
            
            if clean_plan in ["PRO", "ADVANCED", "VIP"]:
                new_expiry = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")
            elif clean_plan == "COMMISSION":
                new_expiry = "LIFETIME (20% Share)"
            else:
                new_expiry = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")
                
            mem.users_db[matched_user]["subscription_expiry"] = new_expiry
            updates["subscription_expiry"] = new_expiry
                
            await asyncio.to_thread(update_user_db_safe, matched_user, updates)
            return {"success": True}
    return {"success": False, "msg": "User not found"}

@app.post("/api/clear-commission/{user}")
async def clear_commission(user: str, x_admin_token: Optional[str] = Header(None)):
    verify_admin_token(x_admin_token)
    matched_user = find_matched_user_key(user)
    if matched_user:
        async with mem.lock:
            mem.users_db[matched_user]["pending_commission"] = 0.0
            await asyncio.to_thread(update_user_db_safe, matched_user, {"pending_commission": 0.0})
            await log_callback(f"💵 Commission Dues Cleared for Client: {matched_user}", target_user="ALL", type_icon="💸", color="#10b981")
            return {"success": True}
    return {"success": False, "msg": "User not found"}

@app.post("/api/update-client-status/{user}")
async def update_client_status(user: str, payload: StatusUpdateModel, x_admin_token: Optional[str] = Header(None)):
    verify_admin_token(x_admin_token)
    matched_user = find_matched_user_key(user)
    if matched_user:
        async with mem.lock:
            mem.users_db[matched_user]["trade_allow"] = payload.trade_allow
            await asyncio.to_thread(update_user_db_safe, matched_user, {"trade_allow": payload.trade_allow})
            return {"success": True}
    return {"success": False, "msg": "User not found"}

@app.post("/api/toggle-engine/{user}")
async def toggle_engine(user: str, x_auth_token: Optional[str] = Header(None)):
    verify_user_token(user, x_auth_token)
    matched_user = find_matched_user_key(user)
    if matched_user:
        async with mem.lock:
            u_data = mem.users_db[matched_user]
            api_key = decode_key(u_data.get("api_key", ""))
            api_secret = decode_key(u_data.get("api_secret", ""))
            is_paper = u_data.get("is_paper_trading", False)
            
            current_status = u_data.get("is_running", False)
            new_status = not current_status
            
            if new_status == True and not is_paper and (not api_key or not api_secret):
                asyncio.create_task(add_log(mem, "⚠️ Scanner Start FAILED: API Keys missing! Turn ON Paper Trading or Save Keys.", target_user=matched_user, type_icon="⚠️", color="#ef4444"))
                return {"success": False, "msg": "API Missing! Turn ON Paper Trading or save keys."}

            u_data["is_running"] = new_status
            await asyncio.to_thread(update_user_db_safe, matched_user, {"is_running": new_status})
            
            status_str = "STARTED 🟢" if new_status else "STOPPED 🔴"
            mode_str = "(PAPER TRADING)" if is_paper else "(LIVE ACCOUNT)"
            asyncio.create_task(add_log(mem, f"Execution Engine {status_str} {mode_str}", target_user=matched_user, type_icon="🎛️", color="#38bdf8"))
            
            return {"success": True}
    return {"success": False, "msg": "User not found"}

@app.post("/api/update-symbols/{user}")
async def update_sym(user: str, payload: ActionModel, x_auth_token: Optional[str] = Header(None)):
    verify_user_token(user, x_auth_token)
    matched_user = find_matched_user_key(user)
    if matched_user:
        async with mem.lock:
            mem.users_db[matched_user]["symbol_switches"] = payload.data
            await asyncio.to_thread(update_user_db_safe, matched_user, {"symbol_switches": payload.data})
            return {"success": True}
    return {"success": False, "msg": "User not found"}

@app.post("/api/update-strategies/{user}")
async def update_strat(user: str, payload: ActionModel, x_auth_token: Optional[str] = Header(None)):
    verify_user_token(user, x_auth_token)
    matched_user = find_matched_user_key(user)
    if matched_user:
        async with mem.lock:
            user_plan = mem.users_db[matched_user].get("subscription_plan", "FREE").upper()
            user_allow = mem.users_db[matched_user].get("trade_allow", True)
            
            if matched_user.lower() != "yunay" and not user_allow:
                return {"success": False, "msg": "Your trading is blocked by the owner."}
            
            clean_switches = {}
            for key, is_enabled in payload.data.items():
                if matched_user.lower() == "yunay":
                    clean_switches[key] = is_enabled
                    continue
                
                is_scenario = key.startswith("SCENARIO") or "OPTION SELLING" in key
                is_test = key in ["BS-BUY", "BS-SELL", "TEST D1 CALL", "TEST D1 PUT"] or "TEST BUY" in key or "TEST SELL" in key
                is_main = not is_scenario and not is_test

                if is_enabled:
                    if is_scenario and user_plan not in ["ADVANCED", "VIP", "COMMISSION"]:
                        clean_switches[key] = False 
                    elif is_main and user_plan not in ["PRO", "ADVANCED", "VIP", "COMMISSION"]:
                        clean_switches[key] = False 
                    else:
                        clean_switches[key] = True
                else:
                    clean_switches[key] = False

            mem.users_db[matched_user]["strategy_switches"] = clean_switches
            await asyncio.to_thread(update_user_db_safe, matched_user, {"strategy_switches": clean_switches})
            return {"success": True, "data": clean_switches}
    return {"success": False, "msg": "User not found"}

@app.post("/api/update-config/{user}")
async def update_config(user: str, payload: ActionModel, x_auth_token: Optional[str] = Header(None)):
    verify_user_token(user, x_auth_token)
    matched_user = find_matched_user_key(user)
    if not matched_user:
        return {"success": False, "msg": "User not found"}
        
    data = payload.data
    updates = {
        "risk_mode": data.get("risk_mode", False), 
        "risk_value": data.get("risk_value", 1000.0),
        "is_paper_trading": data.get("is_paper_trading", False),
        "btc_qty": data.get("btc_qty", 4), 
        "eth_qty": data.get("eth_qty", 4),
        "xaut_qty": data.get("xaut_qty", 1),
        "btc_opt_base_qty": data.get("btc_opt_base_qty", 1.0),
        "btc_opt_avg_qty": data.get("btc_opt_avg_qty", 2.0),
        "eth_opt_base_qty": data.get("eth_opt_base_qty", 1.0),
        "eth_opt_avg_qty": data.get("eth_opt_avg_qty", 2.0),
        "xaut_opt_base_qty": data.get("xaut_opt_base_qty", 1.0),
        "xaut_opt_avg_qty": data.get("xaut_opt_avg_qty", 2.0),
        "telegram_chat_id": data.get("telegram_chat_id", ""),
        "fcm_token": data.get("fcm_token", "")
    }

    if "selected_expiry" in data:
        updates["selected_expiry"] = data["selected_expiry"]
    
    if data.get("api_key"): updates["api_key"] = encode_key(data["api_key"])
    if data.get("api_secret"): updates["api_secret"] = encode_key(data["api_secret"])
    
    if "gemini_api_key" in data: 
        updates["gemini_api_key"] = encode_key(data["gemini_api_key"]) if data["gemini_api_key"] else ""

    async with mem.lock:
        if matched_user in mem.users_db:
            for k, v in list(updates.items()): 
                mem.users_db[matched_user][k] = v
                
    await asyncio.to_thread(update_user_db_safe, matched_user, updates)
    await log_callback(f"💾 RMS & API Configuration Saved Successfully.", target_user=matched_user, type_icon="🔐", color="#10b981")
    return {"success": True}

@app.post("/api/kill-switch/{user}")
async def kill_switch(user: str, x_auth_token: Optional[str] = Header(None)):
    verify_user_token(user, x_auth_token)
    matched_user = find_matched_user_key(user)
    if not matched_user:
        return {"success": False, "msg": "User not found"}
        
    async with mem.lock: u_db_copy = dict(mem.users_db.get(matched_user, {}))
    
    dec_k = decode_key(u_db_copy.get('api_key'))
    dec_s = decode_key(u_db_copy.get('api_secret'))
    is_paper = u_db_copy.get("is_paper_trading", False)
    
    for sym in ["BTCUSD", "ETHUSD", "XAUTUSD"]:
        if not is_paper and dec_k and dec_s:
            await asyncio.to_thread(cancel_all_orders_for_symbol, sym, dec_k, dec_s)
            await asyncio.to_thread(close_position_market, sym, dec_k, dec_s)

        async with mem.lock:
            if sym in mem.active_trades and matched_user in mem.active_trades[sym]: 
                del mem.active_trades[sym][matched_user]
    
    await log_callback("**EMERGENCY SQUARED OFF TRIGGERED!**", target_user=matched_user, type_icon="💥", color="#ef4444")
    return {"success": True}

@app.post("/api/delete-user/{user}")
async def delete_user(user: str, x_admin_token: Optional[str] = Header(None)):
    verify_admin_token(x_admin_token)
    matched_user = find_matched_user_key(user)
    if matched_user:
        async with mem.lock:
            if matched_user in mem.users_db:
                del mem.users_db[matched_user]
        
        def delete_db():
            db = SessionLocal()
            try:
                user_to_delete = db.query(User).filter(func.lower(User.username) == matched_user.lower()).first()
                if user_to_delete:
                    db.delete(user_to_delete)
                    db.commit()
            finally:
                db.close()
                
        await asyncio.to_thread(delete_db)
        await log_callback(f"**Client {matched_user} deleted from terminal mesh.**", target_user="ALL", type_icon="🗑️", color="#ef4444")
        return {"success": True}
    return {"success": False, "msg": "User not found"}

@app.get("/api/analytics/{user}")
async def get_analytics(user: str, x_auth_token: Optional[str] = Header(None)):
    verify_user_token(user, x_auth_token)
    def fetch_history():
        db = SessionLocal()
        try:
            records = db.query(TradeHistory).filter(
                func.lower(TradeHistory.username) == user.strip().lower()
            ).order_by(TradeHistory.id.desc()).limit(200).all()
            
            unique_records = []
            seen_signatures = set()
            
            for r in records:
                time_minute = r.timestamp[:16] if r.timestamp else ""
                sig = f"{r.symbol}_{r.side}_{r.qty}_{r.realized_pnl}_{time_minute}"
                
                if sig not in seen_signatures:
                    seen_signatures.add(sig)
                    unique_records.append(r)
            
            unique_records = unique_records[:100]

            return [{
                "id": r.id, "symbol": r.symbol, "strategy": r.strategy, 
                "side": r.side, "entry_price": r.entry_price, "exit_price": r.exit_price, 
                "realized_pnl": r.realized_pnl, "qty": r.qty, "is_paper": r.is_paper, "timestamp": r.timestamp
            } for r in unique_records]
        finally:
            db.close()
            
    history = await asyncio.to_thread(fetch_history)
    return {"success": True, "history": history}


@app.get("/api/backtest-bot-status")
def get_backtest_bot_status():
    bot = mem.users_db.get("backtest_bot")
    if bot:
        return {"success": True, "is_running": bot.get("is_running", False)}
    return {"success": True, "is_running": False}

@app.post("/api/toggle-backtest-bot")
async def toggle_backtest_bot():
    bot_user = "backtest_bot"
    async with mem.lock:
        if bot_user not in mem.users_db:
            all_strats = DEFAULT_STRATEGY_SWITCHES.copy()
            for s in ALL_STRATEGIES_UI:
                all_strats[s["key"]] = True
            
            new_bot = {
                "password": hash_password("bot_pass"), "api_key": "", "api_secret": "", "gemini_api_key": "",
                "btc_qty": 4, "eth_qty": 4, "xaut_qty": 1,
                "btc_opt_base_qty": 1.0, "btc_opt_avg_qty": 2.0, "eth_opt_base_qty": 1.0, "eth_opt_avg_qty": 2.0, "xaut_opt_base_qty": 1.0, "xaut_opt_avg_qty": 2.0,
                "risk_mode": True, "risk_value": 1000.0, 
                "is_paper_trading": True, "paper_realized_pnl": 0.0,
                "active": True, "is_running": True, 
                "session_token": "", "symbol_switches": {"BTCUSD": True, "ETHUSD": True, "XAUTUSD": True},
                "strategy_switches": all_strats,
                "selected_expiry": {}, 
                "subscription_plan": "OWNER",
                "subscription_expiry": "2099-12-31",
                "payment_status": "ACTIVE",
                "telegram_chat_id": "",
                "trade_allow": True,
                "total_realized_pnl": 0.0,
                "pending_commission": 0.0,
                "fcm_token": ""
            }
            
            db_dict = await asyncio.to_thread(load_users)
            db_dict[bot_user] = new_bot
            await asyncio.to_thread(save_users, db_dict)
            mem.users_db[bot_user] = new_bot
            new_status = True
        else:
            new_status = not mem.users_db[bot_user].get("is_running", False)
            
            all_strats = DEFAULT_STRATEGY_SWITCHES.copy()
            for s in ALL_STRATEGIES_UI:
                all_strats[s["key"]] = True
                
            mem.users_db[bot_user]["is_running"] = new_status
            mem.users_db[bot_user]["risk_mode"] = True       
            mem.users_db[bot_user]["risk_value"] = 1000.0
            mem.users_db[bot_user]["strategy_switches"] = all_strats 
            
            await asyncio.to_thread(update_user_db_safe, bot_user, {
                "is_running": new_status, 
                "risk_mode": True, 
                "risk_value": 1000.0,
                "strategy_switches": all_strats
            })
            
    status_str = "STARTED 🟢" if new_status else "STOPPED 🔴"
    asyncio.create_task(add_log(mem, f"Backtest Ghost Bot {status_str} (AUTO RISK ON)", target_user="ALL", type_icon="🤖", color="#38bdf8"))
    
    return {"success": True, "is_running": new_status}

@app.get("/api/backtest-data")
def get_backtest_data(strategy: str):
    db = SessionLocal()
    try:
        base_query = db.query(TradeHistory).filter(func.lower(TradeHistory.username) == "backtest_bot")
        
        strat_upper = strategy.upper()
        
        if "NATURAL" in strat_upper or strat_upper == "SCENARIO_1":
            query = base_query.filter(TradeHistory.strategy.ilike("%NATURAL%"))
        elif "SLIGHT BEARISH" in strat_upper or strat_upper in ["SCENARIO_2", "SCENARIO_4"]:
            query = base_query.filter(TradeHistory.strategy.ilike("%SLIGHT BEARISH%"))
        elif "SLIGHT BULLISH" in strat_upper or strat_upper in ["SCENARIO_3", "SCENARIO_5"]:
            query = base_query.filter(TradeHistory.strategy.ilike("%SLIGHT Bullish%"))
        elif "BULL RUN" in strat_upper or strat_upper == "SCENARIO_7":
            query = base_query.filter(TradeHistory.strategy.ilike("%BULL RUN%"))
        elif "BLOOD BATH" in strat_upper or strat_upper == "SCENARIO_6":
            query = base_query.filter(TradeHistory.strategy.ilike("%BLOOD BATH%"))
        elif "BOTH SIDE RISKY" in strat_upper or strat_upper in ["SCENARIO_8", "SCENARIO_9"]:
            query = base_query.filter((TradeHistory.strategy.ilike("%SCENARIO 8%")) | (TradeHistory.strategy.ilike("%SCENARIO 9%")))
        elif "OPTION SELLING CE" in strat_upper:
            query = base_query.filter(TradeHistory.strategy.ilike("%OPT SELL CE%"))
        elif "OPTION SELLING PE" in strat_upper:
            query = base_query.filter(TradeHistory.strategy.ilike("%OPT SELL PE%"))
        else:
            query = base_query.filter(func.lower(TradeHistory.strategy) == strategy.lower())

        records = query.order_by(TradeHistory.id.desc()).limit(200).all()
        
        unique_records = []
        seen_signatures = set()
        
        for r in records:
            time_minute = r.timestamp[:16] if r.timestamp else ""
            sig = f"{r.symbol}_{r.side}_{r.qty}_{r.realized_pnl}_{time_minute}"
            
            if sig not in seen_signatures:
                seen_signatures.add(sig)
                unique_records.append(r)
                
        unique_records = unique_records[:100]
        
        total_trades = len(unique_records)
        wins = sum(1 for r in unique_records if r.realized_pnl > 0)
        win_rate = (wins / total_trades * 100) if total_trades > 0 else 0
        total_profit = sum(r.realized_pnl for r in unique_records)

        return {
            "success": True,
            "total_trades": total_trades,
            "win_rate": round(win_rate, 2),
            "total_profit": round(total_profit, 2),
            "history": [{
                "timestamp": r.timestamp,
                "symbol": r.symbol,
                "side": r.side,
                "entry_price": r.entry_price,
                "exit_price": r.exit_price,
                "pnl": r.realized_pnl,
                "qty": r.qty
            } for r in unique_records]
        }
    except Exception as e:
        return {"success": False, "error": str(e)}
    finally:
        db.close()
