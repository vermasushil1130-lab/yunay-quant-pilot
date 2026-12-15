# components.py
import asyncio
import threading
import os
import requests
import datetime
import time 
import json
import redis
import hashlib
import secrets
from dotenv import load_dotenv
from sqlalchemy import create_engine, Column, Integer, String, Float, Boolean, JSON, text, DateTime
from sqlalchemy.orm import sessionmaker, declarative_base
from cryptography.fernet import Fernet 

# 🔥 FIREBASE REST API SETUP (No firebase_admin needed) 🔥
import google.auth.transport.requests
from google.oauth2 import service_account

SCOPES = ['https://www.googleapis.com/auth/firebase.messaging']
SERVICE_ACCOUNT_FILE = 'serviceAccountKey.json'

try:
    with open(SERVICE_ACCOUNT_FILE, 'r') as f:
        cred_data = json.load(f)
        FIREBASE_PROJECT_ID = cred_data.get("project_id")
    
    firebase_credentials = service_account.Credentials.from_service_account_file(
        SERVICE_ACCOUNT_FILE, scopes=SCOPES)
    print("✅ Firebase REST API Ready!")
except Exception as e:
    print("⚠️ Firebase Key Not Found or Invalid (Push notifications won't work):", e)
    firebase_credentials = None
    FIREBASE_PROJECT_ID = None

try:
    from test_strategy import TESTING_STRATEGIES_UI
except ImportError:
    TESTING_STRATEGIES_UI = []

load_dotenv(override=True) 

DATABASE_URL = os.getenv("DB_URL", "sqlite:///./local_database.db")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
ADMIN_DEFAULT_PASSWORD = os.getenv("ADMIN_PASSWORD", "1122")

KEY_FILE = "secret.key"
_env_key = os.getenv("ENCRYPTION_KEY")
if _env_key:
    SECRET_KEY = _env_key.encode()
elif os.path.exists(KEY_FILE):
    with open(KEY_FILE, "rb") as f:
        SECRET_KEY = f.read()
else:
    SECRET_KEY = Fernet.generate_key()
    with open(KEY_FILE, "wb") as f:
        f.write(SECRET_KEY)

fernet_cipher = Fernet(SECRET_KEY)

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode('utf-8')).hexdigest()

def generate_session_token() -> str:
    return secrets.token_hex(32)

MAIN_STRATEGIES_UI = [
    {"key": "2-STAR BUY", "label": "1. 2-STAR BUY BREAKOUT", "color": "#00ff00"},
    {"key": "2-STAR SELL", "label": "2. 2-STAR SELL BREAKOUT", "color": "#ff0000"},
    {"key": "5-STAR LONG", "label": "3. 5-STAR LONG", "color": "#00ff00"},
    {"key": "5-STAR SHORT", "label": "4. 5-STAR SHORT", "color": "#ff0000"},
    {"key": "5-STAR BUY", "label": "5. 5-STAR BUY BREAKOUT", "color": "#00ff00"},
    {"key": "5-STAR SELL", "label": "6. 5-STAR SELL BREAKOUT", "color": "#ff0000"}
]

SCENARIO_STRATEGIES_UI = [
    {"key": "SCENARIO_1", "label": "1. Natural (Neutral)", "color": "#38bdf8"},
    {"key": "SCENARIO_2", "label": "2. Slight Bearish", "color": "#ef4444"},
    {"key": "SCENARIO_3", "label": "3. Slight Bullish", "color": "#10b981"},
    {"key": "SCENARIO_4", "label": "4. Bull Run", "color": "#00e676"},
    {"key": "SCENARIO_5", "label": "5. Blood Bath", "color": "#ff0000"},
    {"key": "SCENARIO_6", "label": "6. Both Side Risky", "color": "#f59e0b"}
]

D_LINE_STRATEGIES = [
    {"key": "TEST D1 CALL", "label": "7. TEST D1 CALL (PE Buy)", "color": "#3b82f6"},
    {"key": "TEST D1 PUT", "label": "8. TEST D1 PUT (CE Buy)", "color": "#3b82f6"}
]

OPTION_SELLING_STRATEGIES = [
    {"key": "OPTION SELLING CE", "label": "9. OPT SELLING CE (D1 Call)", "color": "#ef4444"},
    {"key": "OPTION SELLING PE", "label": "10. OPT SELLING PE (D1 Put)", "color": "#10b981"}
]

ALL_STRATEGIES_UI = MAIN_STRATEGIES_UI + TESTING_STRATEGIES_UI + SCENARIO_STRATEGIES_UI + D_LINE_STRATEGIES + OPTION_SELLING_STRATEGIES

DEFAULT_STRATEGY_SWITCHES = {
    "2-STAR BUY": False, "2-STAR SELL": False,
    "5-STAR LONG": False, "5-STAR SHORT": False,
    "5-STAR BUY": False, "5-STAR SELL": False,
    "BS-BUY": False, "BS-SELL": False,
    "TEST BUY": False, "TEST SELL": False,
    "SCENARIO_1": False, "SCENARIO_2": False, "SCENARIO_3": False,
    "SCENARIO_4": False, "SCENARIO_5": False, "SCENARIO_6": False,
    "SCENARIO_7": False, "SCENARIO_8": False, "SCENARIO_9": False,
    "TEST D1 CALL": False, "TEST D1 PUT": False,
    "OPTION SELLING CE": False, "OPTION SELLING PE": False
}

DEFAULT_SYMBOLS_SWITCHES = {
    "BTCUSD": True, "ETHUSD": True, "XAUTUSD": True
}

REDIS_HOST = os.getenv("REDIS_HOST", "learning-swine-93342.upstash.io")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", "")

redis_client = None
try:
    if REDIS_PASSWORD:
        redis_client = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, password=REDIS_PASSWORD, ssl=True, ssl_cert_reqs="none", decode_responses=True)
        redis_client.ping()
except Exception:
    redis_client = None

connect_args = {"sslmode": "require"} if DATABASE_URL.startswith("postgres") else {"check_same_thread": False, "timeout": 20}
engine = create_engine(DATABASE_URL, pool_size=1 if DATABASE_URL.startswith("sqlite") else 15, max_overflow=0 if DATABASE_URL.startswith("sqlite") else 20, pool_timeout=30, pool_pre_ping=True, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class TradeHistory(Base):
    __tablename__ = "trade_history_v4" 
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    username = Column(String, index=True)
    symbol = Column(String)
    strategy = Column(String)
    side = Column(String)
    entry_price = Column(Float)
    exit_price = Column(Float)
    realized_pnl = Column(Float)
    qty = Column(Float, default=0.0)
    is_paper = Column(Boolean, default=False)
    timestamp = Column(String)

class User(Base):
    __tablename__ = "users_v2"
    username = Column(String, primary_key=True, index=True)
    password = Column(String)
    active_broker = Column(String, default="delta")
    api_key = Column(String, default="")          
    api_secret = Column(String, default="")       
    
    btc_qty = Column(Float, default=4.0) 
    eth_qty = Column(Float, default=4.0) 
    xaut_qty = Column(Float, default=4.0)
    btc_opt_base_qty = Column(Float, default=1.0)
    btc_opt_avg_qty = Column(Float, default=2.0)
    eth_opt_base_qty = Column(Float, default=1.0)
    eth_opt_avg_qty = Column(Float, default=2.0)
    xaut_opt_base_qty = Column(Float, default=1.0)
    xaut_opt_avg_qty = Column(Float, default=2.0)
    
    risk_mode = Column(Boolean, default=False)
    risk_value = Column(Float, default=1000.0) 
    
    is_paper_trading = Column(Boolean, default=False)
    paper_realized_pnl = Column(Float, default=0.0)
    
    active = Column(Boolean, default=True)
    trade_allow = Column(Boolean, default=True)
    is_running = Column(Boolean, default=False)
    session_token = Column(String, default="")
    symbol_switches = Column(JSON, default=DEFAULT_SYMBOLS_SWITCHES)
    strategy_switches = Column(JSON, default=DEFAULT_STRATEGY_SWITCHES)
    selected_expiry = Column(JSON, default={}) # 🔥 NAYA COLUMN EXPIRY KE LIYE 🔥
    subscription_plan = Column(String, default="FREE") 
    subscription_expiry = Column(String, default="") 
    payment_status = Column(String, default="TRIAL_ACTIVE")
    telegram_chat_id = Column(String, default="")
    total_realized_pnl = Column(Float, default=0.0)
    pending_commission = Column(Float, default=0.0)
    fcm_token = Column(String, default="")
    gemini_api_key = Column(String, default="") 

Base.metadata.create_all(bind=engine)

# 🔥 Database structure update safely 🔥
try:
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE users_v2 ADD COLUMN fcm_token VARCHAR DEFAULT '';"))
except Exception: pass

try:
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE users_v2 ADD COLUMN gemini_api_key VARCHAR DEFAULT '';"))
except Exception: pass

try:
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE users_v2 ADD COLUMN selected_expiry VARCHAR DEFAULT '{}';"))
except Exception: pass

db_lock = threading.Lock() 

class GlobalEngineMemory:
    def __init__(self):
        self.lock = asyncio.Lock() 

        self.ai_sentiment = {
            "score": 0,
            "outlook": "NEUTRAL",
            "reasoning": "",
            "news": "",
            "last_updated": 0
        }
        
        self.current_market_scenario = {"BTCUSD": 1, "ETHUSD": 1, "XAUTUSD": 1}
        
        self.symbol_locks = {
            "BTCUSD": asyncio.Lock(),
            "ETHUSD": asyncio.Lock(),
            "XAUTUSD": asyncio.Lock()
        }
        
        self.trade_cooldowns = {
            "BTCUSD": 0.0,
            "ETHUSD": 0.0,
            "XAUTUSD": 0.0
        }
        
        self.users_db = {}
        self.active_trades = {}
        self.ordered_candles = {}
        self.is_processing = False
        self.option_chain_data = {"BTC": {}, "ETH": {}, "XAUT": {}}
        try: self.server_ip = requests.get("https://api.ipify.org", timeout=3).text
        except Exception: self.server_ip = "Offline"
        
        self.last_triggered_setup_info = {
            "BTCUSD": {"entry": "-", "sl": "-", "t1": "-", "t2": "-", "status": "⏳ **SCANNING FOR SETUPS...**", "live_pnl": 0.0},
            "ETHUSD": {"entry": "-", "sl": "-", "t1": "-", "t2": "-", "status": "⏳ **SCANNING FOR SETUPS...**", "live_pnl": 0.0},
            "XAUTUSD": {"entry": "-", "sl": "-", "t1": "-", "t2": "-", "status": "⏳ **SCANNING FOR SETUPS...**", "live_pnl": 0.0}
        }
        self.strategy_metrics = {s["key"]: {"triggers": 0} for s in ALL_STRATEGIES_UI}
        self.last_terminal_logs = [{"timestamp": "00:00:00", "user": "ALL", "msg": "🚀 Algo Controller Activated.", "color": "#38bdf8"}]
        
        self.ticker_feeds = {
            "BTCUSD": {"ltp": 0.0, "rsi_1m": 0.0, "rsi_5m": 0.0, "rsi_15m": 0.0},
            "ETHUSD": {"ltp": 0.0, "rsi_1m": 0.0, "rsi_5m": 0.0, "rsi_15m": 0.0},
            "XAUTUSD": {"ltp": 0.0, "rsi_1m": 0.0, "rsi_5m": 0.0, "rsi_15m": 0.0}
        }
        if redis_client: self._restore_from_redis()

    def _restore_from_redis(self):
        try:
            saved_trades = redis_client.get("algo:active_trades_delta")
            if saved_trades:
                self.active_trades = json.loads(saved_trades)
            saved_logs = redis_client.get("algo:terminal_logs")
            if saved_logs:
                self.last_terminal_logs = json.loads(saved_logs)
            saved_cooldowns = redis_client.get("algo:trade_cooldowns")
            if saved_cooldowns:
                self.trade_cooldowns = json.loads(saved_cooldowns)
        except Exception: pass

    def sync_to_redis(self):
        if redis_client:
            try: 
                redis_client.set("algo:active_trades_delta", json.dumps(self.active_trades))
                redis_client.set("algo:trade_cooldowns", json.dumps(self.trade_cooldowns))
            except Exception: pass

def encode_key(k): 
    return fernet_cipher.encrypt(k.encode('utf-8')).decode('utf-8') if k else ""

def decode_key(k): 
    try: return fernet_cipher.decrypt(k.encode('utf-8')).decode('utf-8') if k else ""
    except Exception: return ""

def load_users():
    with db_lock:
        db = SessionLocal()
        try:
            users = db.query(User).all()
            if not users:
                admin_strats = {s["key"]: True for s in ALL_STRATEGIES_UI}
                admin = User(username="yunay", password=hash_password(ADMIN_DEFAULT_PASSWORD), active=True, is_running=True, symbol_switches=DEFAULT_SYMBOLS_SWITCHES, strategy_switches=admin_strats, subscription_plan="OWNER", subscription_expiry="2099-12-31", trade_allow=True)
                db.add(admin)
                db.commit()
                users = [admin]
            db_dict = {}
            for u in users:
                user_strats = dict(u.strategy_switches) if u.strategy_switches else {}
                merged_strats = DEFAULT_STRATEGY_SWITCHES.copy()
                merged_strats.update(user_strats)
                
                user_syms = dict(u.symbol_switches) if u.symbol_switches else {}
                merged_syms = DEFAULT_SYMBOLS_SWITCHES.copy()
                merged_syms.update(user_syms)
                
                # 🔥 FIX: Safely parse expiry from database 🔥
                raw_exp = getattr(u, 'selected_expiry', {})
                if isinstance(raw_exp, str):
                    try:
                        safe_exp = json.loads(raw_exp)
                    except:
                        safe_exp = {}
                else:
                    safe_exp = raw_exp or {}
                    
                if not isinstance(safe_exp, dict):
                    safe_exp = {}
                
                db_dict[u.username] = {
                    "password": u.password, 
                    "active_broker": getattr(u, 'active_broker', "delta"),
                    "api_key": u.api_key, "api_secret": u.api_secret,
                    "btc_qty": u.btc_qty, "eth_qty": u.eth_qty, "xaut_qty": getattr(u, 'xaut_qty', 4.0),
                    "btc_opt_base_qty": getattr(u, 'btc_opt_base_qty', 1.0),
                    "btc_opt_avg_qty": getattr(u, 'btc_opt_avg_qty', 2.0),
                    "eth_opt_base_qty": getattr(u, 'eth_opt_base_qty', 1.0),
                    "eth_opt_avg_qty": getattr(u, 'eth_opt_avg_qty', 2.0),
                    "xaut_opt_base_qty": getattr(u, 'xaut_opt_base_qty', 1.0),
                    "xaut_opt_avg_qty": getattr(u, 'xaut_opt_avg_qty', 2.0),
                    "risk_mode": u.risk_mode, "risk_value": u.risk_value, 
                    "is_paper_trading": getattr(u, 'is_paper_trading', False),
                    "paper_realized_pnl": getattr(u, 'paper_realized_pnl', 0.0),
                    "active": u.active, "is_running": u.is_running, "session_token": u.session_token,
                    "trade_allow": getattr(u, 'trade_allow', True),
                    "symbol_switches": merged_syms,
                    "strategy_switches": merged_strats,
                    "selected_expiry": safe_exp, # 🔥 FIXED EXPIRY GETTER 🔥
                    "subscription_plan": u.subscription_plan,
                    "subscription_expiry": u.subscription_expiry,
                    "payment_status": u.payment_status,
                    "telegram_chat_id": u.telegram_chat_id or "",
                    "total_realized_pnl": getattr(u, 'total_realized_pnl', 0.0),
                    "pending_commission": getattr(u, 'pending_commission', 0.0),
                    "fcm_token": getattr(u, 'fcm_token', ""),
                    "gemini_api_key": getattr(u, 'gemini_api_key', "") 
                }
            return db_dict
        finally: db.close()


def save_users(db_dict):
    with db_lock:
        db = SessionLocal()
        try:
            for uname, data in list(db_dict.items()):
                u = db.query(User).filter(User.username == uname).first()
                if not u:
                    u = User(username=uname)
                    db.add(u)
                for key, val in data.items():
                    setattr(u, key, val)
            db.commit()
        finally: db.close()

def update_user_db_safe(user, updates_dict):
    with db_lock:
        db = SessionLocal()
        try:
            u = db.query(User).filter(User.username == user).first()
            if u:
                for key, value in updates_dict.items(): setattr(u, key, value)
                db.commit()
        finally: db.close()

def send_telegram_alert(msg, chat_id=None):
    if not TELEGRAM_BOT_TOKEN: return
    target_id = chat_id if chat_id else TELEGRAM_CHAT_ID
    if not target_id: return
    try: requests.post(f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage", json={"chat_id": target_id, "text": msg, "parse_mode": "HTML"}, timeout=10)
    except Exception: pass

def send_firebase_push_notification(fcm_token, title, body):
    if not firebase_credentials or not FIREBASE_PROJECT_ID or not fcm_token:
        return
    try:
        request = google.auth.transport.requests.Request()
        firebase_credentials.refresh(request)
        access_token = firebase_credentials.token
        url = f"https://fcm.googleapis.com/v1/projects/{FIREBASE_PROJECT_ID}/messages:send"
        headers = {'Authorization': f'Bearer {access_token}', 'Content-Type': 'application/json; UTF-8'}
        payload = {"message": {"token": fcm_token, "notification": {"title": title, "body": body}}}
        response = requests.post(url, headers=headers, json=payload, timeout=10)
    except Exception as e:
        print(f"Failed to send FCM Push via REST: {e}")

async def add_log(mem, msg, target_user="ALL", type_icon="🚀", color="#ffff00"):
    ist_time = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=5, minutes=30)
    timestamp = ist_time.strftime("%H:%M:%S")
    formatted_msg = f"{type_icon} {msg}"
    log_entry = {"timestamp": timestamp, "user": target_user, "msg": formatted_msg, "color": color}
    
    async with mem.lock:  
        mem.last_terminal_logs.insert(0, log_entry)
        if len(mem.last_terminal_logs) > 60: mem.last_terminal_logs.pop() 
        
        if redis_client:
            try: redis_client.set("algo:terminal_logs", json.dumps(mem.last_terminal_logs))
            except Exception: pass
        
        target_chat_id = None
        target_fcm_token = None
        
        if target_user != "ALL":
            u_db = mem.users_db.get(target_user)
            if u_db:
                target_chat_id = u_db.get("telegram_chat_id")
                target_fcm_token = u_db.get("fcm_token")
        else:
            target_chat_id = TELEGRAM_CHAT_ID 
            for u_name, u_data in mem.users_db.items():
                if u_data.get("fcm_token"):
                    asyncio.create_task(asyncio.to_thread(send_firebase_push_notification, u_data.get("fcm_token"), "Global Market Alert", formatted_msg.replace('**', '')))

    if target_chat_id:
        asyncio.create_task(asyncio.to_thread(send_telegram_alert, f"🕒 <b>{timestamp}</b>\n👤 <b>User:</b> {target_user}\n{formatted_msg.replace('**', '')}", target_chat_id))
    
    if target_fcm_token and target_user != "ALL":
        clean_msg = formatted_msg.replace('**', '')
        asyncio.create_task(asyncio.to_thread(send_firebase_push_notification, target_fcm_token, "Yunay Algo Alert", clean_msg))
