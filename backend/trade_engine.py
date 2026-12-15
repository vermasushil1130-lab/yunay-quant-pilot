import asyncio
import aiohttp
import json
import time
import math
import socket
import random
from ai_agent import run_post_trade_autopsy

# 🔥 IMPORTS FROM OUR EXISTING 'order_manager.py' 🔥
from order_manager import (
    get_ws_signature,
    async_place_stop_loss,
    async_amend_order,
    async_place_limit_profit_target,
    async_cancel_order,
    async_get_open_position_qty,
    cancel_all_orders_for_symbol,
    get_open_position_qty_sync,
    close_position_market,
    queued_order_worker,
    send_signed_request_sync
)

from strategy import async_get_signal
from test_strategy import async_get_test_signal
from components import update_user_db_safe

LIVE_QTY_CACHE = {} 
order_queue_limiter = asyncio.Semaphore(5)

CONTRACT_MULTIPLIERS = {
    "BTCUSD": 1000.0,
    "ETHUSD": 100.0,
    "XAUTUSD": 10.0
}

def save_trade_history_sync(user, sym, strategy, side, entry, exit_price, pnl, is_paper, qty=0.0):
    from components import SessionLocal, TradeHistory
    import datetime 
    import time as sys_time
    
    # 🔥 ANTI-RACE CONDITION (RETRY LOOP) 🔥
    for attempt in range(5):
        db = SessionLocal()
        try:
            ist_now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=5, minutes=30)
            ist_timestamp = ist_now.strftime("%Y-%m-%d %H:%M:%S")

            hist = TradeHistory(
                username=user, symbol=sym, strategy=strategy, side=side,
                entry_price=entry, exit_price=exit_price, realized_pnl=pnl,
                qty=qty, is_paper=is_paper, timestamp=ist_timestamp 
            )
            db.add(hist)
            db.commit()
            return True 
        except Exception as e:
            db.rollback()
            if attempt == 4:
                raise e 
            sys_time.sleep(1) 
        finally:
            db.close()

async def start_delta_websocket(shared_mem, add_log):
    url = "wss://socket.india.delta.exchange"
    retry_delay = 2
    while True:
        try:
            conn = aiohttp.TCPConnector(family=socket.AF_INET)
            async with aiohttp.ClientSession(connector=conn) as session:
                async with session.ws_connect(url, heartbeat=30, receive_timeout=100) as ws:
                    retry_delay = 2
                    payload = {"type": "subscribe", "payload": {"channels": [{"name": "v2/ticker", "symbols": ["BTCUSD", "ETHUSD", "XAUTUSD"]}]}}
                    await ws.send_json(payload)
                    async for msg in ws:
                        if msg.type == aiohttp.WSMsgType.TEXT:
                            try:
                                data = json.loads(msg.data)
                                if data.get("type") == "v2/ticker" and "symbol" in data:
                                    sym = data["symbol"]
                                    raw_price = data.get("mark_price", data.get("close"))
                                    if raw_price is not None:
                                        ltp = float(raw_price)
                                        if ltp > 0:
                                            async with shared_mem.lock: 
                                                if sym not in shared_mem.ticker_feeds:
                                                    shared_mem.ticker_feeds[sym] = {"ltp": 0.0, "rsi_1m": 0.0, "rsi_5m": 0.0, "rsi_15m": 0.0}
                                                shared_mem.ticker_feeds[sym]["ltp"] = ltp
                            except Exception:
                                pass
        except Exception as e: 
            await asyncio.sleep(retry_delay)
            retry_delay = min(retry_delay * 2, 60)

async def start_private_user_websocket(user, api_key, api_secret):
    url = "wss://socket.india.delta.exchange"
    retry_delay = 2
    while True:
        try:
            conn = aiohttp.TCPConnector(family=socket.AF_INET)
            async with aiohttp.ClientSession(connector=conn) as session:
                async with session.ws_connect(url, heartbeat=30, receive_timeout=100) as ws:
                    retry_delay = 2
                    timestamp = str(int(time.time()))
                    sig = get_ws_signature(api_secret, timestamp)
                    auth_payload = {"type": "auth", "payload": {"api-key": api_key, "signature": sig, "timestamp": timestamp}}
                    await ws.send_json(auth_payload)
                    await asyncio.sleep(1) 
                    sub_payload = {"type": "subscribe", "payload": {"channels": [{"name": "positions"}]}}
                    await ws.send_json(sub_payload)
                    
                    async for msg in ws:
                        if msg.type == aiohttp.WSMsgType.TEXT:
                            data = json.loads(msg.data)
                            msg_type = data.get("type", "")
                            if "positions" in msg_type:
                                payload = data.get("payload", data.get("data", []))
                                if isinstance(payload, list):
                                    if len(payload) == 0:
                                        LIVE_QTY_CACHE[f"BTCUSD_{user}"] = 0
                                        LIVE_QTY_CACHE[f"ETHUSD_{user}"] = 0
                                        LIVE_QTY_CACHE[f"XAUTUSD_{user}"] = 0 
                                    for pos in payload:
                                        sym = pos.get("product_symbol", pos.get("symbol", "")).replace(".P", "")
                                        if sym: 
                                            LIVE_QTY_CACHE[f"{sym}_{user}"] = abs(int(float(pos.get("size", 0))))
                                elif isinstance(payload, dict):
                                    sym = payload.get("product_symbol", payload.get("symbol", "")).replace(".P", "")
                                    if sym: 
                                        LIVE_QTY_CACHE[f"{sym}_{user}"] = abs(int(float(payload.get("size", 0))))
        except Exception: 
            await asyncio.sleep(retry_delay)
            retry_delay = min(retry_delay * 2, 60)

async def reconciliation_worker(shared_mem, add_log, decode_key):
    symbols_to_monitor = ["BTCUSD", "ETHUSD", "XAUTUSD"] 
    while True:
        try:
            await asyncio.sleep(4) 
            async with shared_mem.lock: 
                users_copy = shared_mem.users_db.copy()
            
            conn = aiohttp.TCPConnector(family=socket.AF_INET)
            async with aiohttp.ClientSession(connector=conn) as session:
                for user, u_db in users_copy.items():
                    if u_db.get('is_paper_trading'): continue
                    if not u_db.get('api_key') or not u_db.get('active'): continue
                    api_key = decode_key(u_db.get('api_key'))
                    api_secret = decode_key(u_db.get('api_secret'))
                    if not api_key or not api_secret: continue
                    try:
                        res = await asyncio.to_thread(send_signed_request_sync, "GET", "/v2/positions/margined", api_key, api_secret)
                        if res and isinstance(res, dict) and res.get("success"):
                            actual_positions = {"BTCUSD": 0, "ETHUSD": 0, "XAUTUSD": 0} 
                            positions = res.get("result")
                            if isinstance(positions, list):
                                for pos in positions:
                                    api_sym = pos.get("product_symbol", "")
                                    for sym in symbols_to_monitor:
                                        if sym in api_sym or api_sym in sym: 
                                            actual_positions[sym] = abs(int(float(pos.get("size", 0))))
                            
                            for sym in symbols_to_monitor:
                                exchange_size = actual_positions[sym]
                                LIVE_QTY_CACHE[f"{sym}_{user}"] = exchange_size
                                async with shared_mem.lock:
                                    user_trades = shared_mem.active_trades.get(sym, {}).get(user, [])
                                    has_any_trade = len(user_trades) > 0
                                if exchange_size > 0 and not has_any_trade:
                                    await add_log(f"👻 Ghost Position Detected on {sym}! Algo memory was empty. Squaring off!", target_user=user, type_icon="🔥", color="#ef4444")
                                    await asyncio.to_thread(cancel_all_orders_for_symbol, sym, api_key, api_secret)
                                    await asyncio.sleep(0.5)
                                    side = "sell"
                                    if isinstance(positions, list):
                                        for p in positions:
                                            if sym in p.get("product_symbol", ""):
                                                side = "sell" if p.get("side") == "long" else "buy"
                                                break
                                    payload = {"product_symbol": sym, "size": int(exchange_size), "side": side, "order_type": "market_order", "reduce_only": True}
                                    await asyncio.to_thread(send_signed_request_sync, "POST", "/v2/orders", api_key, api_secret, payload)
                                    await asyncio.sleep(1)
                                    await asyncio.to_thread(cancel_all_orders_for_symbol, sym, api_key, api_secret)
                    except Exception: 
                        continue
        except Exception: 
            await asyncio.sleep(5)

async def fire_all_orders_concurrently(eligible_users, sym, side, entry):
    conn = aiohttp.TCPConnector(family=socket.AF_INET)
    async with aiohttp.ClientSession(connector=conn) as session:
        tasks = []
        paper_results = []
        
        for u in eligible_users:
            if u.get('is_paper'):
                paper_results.append({"success": True, "user": u['user'], "order_id": f"PAPER_ENTRY_{int(time.time()*1000)}"})
                continue
                
            final_stop = str(round(float(entry) * 2) / 2) if "BTCUSD" in sym else str(round(float(entry) * 20) / 20)
            
            payload = {
                "product_symbol": sym, 
                "size": int(u['qty']), 
                "side": side.lower(), 
                "order_type": "market_order", 
                "stop_order_type": "stop_loss_order", 
                "stop_price": final_stop, 
                "reduce_only": False
            }
            
            tasks.append(asyncio.create_task(queued_order_worker(session, u, payload, order_queue_limiter)))
        
        results = []
        if tasks:
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
        formatted_results = paper_results.copy()
        
        for res_tuple in results:
            if isinstance(res_tuple, Exception):
                continue
                
            u, r = res_tuple
            
            if isinstance(r, dict) and r.get("success"): 
                formatted_results.append({"success": True, "user": u['user'], "order_id": r["result"].get("id")})
            else: 
                formatted_results.append({"success": False, "user": u['user'], "error": str(r.get("error", "Price Breached or Execution Failed")) if isinstance(r, dict) else str(r)})
                    
        return formatted_results

async def core_execution_engine(shared_mem, add_log, decode_key):
    await add_log("System Booting: Verifying existing positions...", type_icon="🔍", color="#38bdf8")
    for sym in ["BTCUSD", "ETHUSD", "XAUTUSD"]: 
        async with shared_mem.lock: 
            users_in_sym = list(shared_mem.active_trades.get(sym, {}).keys())
        for user in users_in_sym:
            async with shared_mem.lock: 
                u_db = shared_mem.users_db.get(user)
            if u_db and u_db.get('api_key'):
                if u_db.get('is_paper_trading'): continue
                dec_k, dec_s = decode_key(u_db.get('api_key')), decode_key(u_db.get('api_secret'))
                if dec_k and dec_s:
                    qty = await asyncio.to_thread(get_open_position_qty_sync, sym, dec_k, dec_s)
                    if qty == 0 or qty is None:
                        async with shared_mem.lock: 
                            shared_mem.active_trades[sym][user] = [] 
                            shared_mem.last_triggered_setup_info[sym] = {"entry": "-", "sl": "-", "t1": "-", "t2": "-", "status": "⏳ **SCANNING FOR SETUPS...**", "live_pnl": 0.0}
                        shared_mem.sync_to_redis()
                else:
                    async with shared_mem.lock: 
                        shared_mem.active_trades[sym][user] = [] 
                        shared_mem.last_triggered_setup_info[sym] = {"entry": "-", "sl": "-", "t1": "-", "t2": "-", "status": "⏳ **SCANNING FOR SETUPS...**", "live_pnl": 0.0}
                    shared_mem.sync_to_redis()
    
    asyncio.create_task(start_delta_websocket(shared_mem, add_log))
    asyncio.create_task(reconciliation_worker(shared_mem, add_log, decode_key))
    await add_log("WebSocket & Security Reconciliation Started 🟢", type_icon="🌐", color="#10b981")
    
    async with shared_mem.lock:
        for u_name, u_data in shared_mem.users_db.items():
            if u_data.get('is_paper_trading'): continue
            k, s = decode_key(u_data.get('api_key')), decode_key(u_data.get('api_secret'))
            if k and s: 
                asyncio.create_task(start_private_user_websocket(u_name, k, s))

    last_candle_minute = int(time.time() // 60)

    async def force_close_trade_bg(sym, k, s, user, qty, side, reason, is_paper=False):
        if not is_paper:
            await asyncio.to_thread(cancel_all_orders_for_symbol, sym, k, s)
            await asyncio.sleep(0.5)
            payload = {"product_symbol": sym, "size": int(qty), "side": side.lower(), "order_type": "market_order", "reduce_only": True}
            await asyncio.to_thread(send_signed_request_sync, "POST", "/v2/orders", k, s, payload)
        
        async with shared_mem.lock:
            if sym in shared_mem.active_trades and user in shared_mem.active_trades[sym]:
                shared_mem.active_trades[sym][user] = []
            shared_mem.last_triggered_setup_info[sym] = {
                "entry": "-", "sl": "-", "t1": "-", "t2": "-", 
                "status": "🛑 CLOSED (CONFIRMED FLAT)", "live_pnl": 0.0
            }
            shared_mem.trade_cooldowns[sym] = time.time()
        shared_mem.sync_to_redis()
        await add_log(f"🚨 🚨 {reason} on {sym}. Force Squared Off. 🚨 🚨", target_user=user, type_icon="🛑", color="#ff0000")

    async def cancel_orders_bg(sym, k, s, trade_obj=None, usr="", is_paper=False):
        if is_paper: return
        for _ in range(2):
            await asyncio.to_thread(cancel_all_orders_for_symbol, sym, k, s)
            await asyncio.sleep(0.5)
            
        try:
            conn = aiohttp.TCPConnector(family=socket.AF_INET)
            async with aiohttp.ClientSession(connector=conn) as session:
                if trade_obj and usr:
                    for key in ['entry_order_id', 'exchange_sl_id', 'exchange_t1_id', 'exchange_t2_id', 'exchange_t21_id']:
                        o_id = trade_obj.get(key)
                        if o_id: 
                            for _ in range(3):
                                res = await async_cancel_order(session, usr, o_id, sym, k, s, is_paper)
                                if isinstance(res, dict) and res.get("success"): break
                                await asyncio.sleep(0.3)
                            
                for state in ["open", "pending", "untriggered"]:
                    res = await asyncio.to_thread(send_signed_request_sync, "GET", "/v2/orders", k, s, query=f"?product_symbol={sym}&state={state}")
                    if res and isinstance(res, dict) and res.get("success") and res.get("result"):
                        for order in res["result"]:
                            await async_cancel_order(session, usr, order.get("id"), sym, k, s, is_paper)
        except Exception: pass

    async def _handle_targets_and_sl(tasks, locked_trades_batch):
        try:
            conn = aiohttp.TCPConnector(family=socket.AF_INET)
            async with aiohttp.ClientSession(connector=conn) as session:
                cancel_tasks = [t for t in tasks if t.get('type') == 'cancel']
                for req in cancel_tasks:
                    if not req.get('is_paper'):
                        await async_cancel_order(session, req['user'], req['order_id'], req['sym'], req['api_key'], req['api_secret'], req.get('is_paper'))
                
                sl_tasks = [t for t in tasks if t.get('type') in ['sl', 'trailing_sl', 'amend_sl']]
                for req in sl_tasks:
                    trade_side = req['trade_ref']['side']
                    req['side'] = "buy" if trade_side == "sell" else "sell"
                    display_name = req.get('target_name', 'SL')
                    sym = req.get('sym', '')
                    qty = req.get('qty', 0)
                    is_paper = req.get('is_paper', False)
                    
                    success_flag = False
                    for attempt in range(10): 
                        if is_paper:
                            success_flag = True
                            res = {"success": True, "order_id": f"PAPER_SL_{int(time.time()*1000)}"}
                        elif req['type'] == 'amend_sl' and req.get('order_id') and attempt < 3:
                            res = await async_amend_order(session, req['user'], req['order_id'], req['sym'], qty, req['price'], req['api_key'], req['api_secret'], is_paper, is_sl=True)
                        else:
                            res = await async_place_stop_loss(session, req['user'], req['sym'], qty, req['side'], req['price'], req['api_key'], req['api_secret'], is_paper)
                        
                        if isinstance(res, dict) and res.get("success"):
                            success_flag = True
                            if 'trade_ref' in req and 'target_key' in req:
                                req['trade_ref'][req['target_key']] = res["order_id"]
                                shared_mem.sync_to_redis() 
                            action_word = "AMENDED" if (req['type'] == 'amend_sl' and attempt < 3) else "FAST Placed"
                            await add_log(f"⚡ {action_word} [{display_name}] ({req['side'].upper()}) for {sym} @ ${req.get('price')} | Qty: {qty}", target_user=req.get('user'), type_icon="🛡️", color="#10b981")
                            break 
                        else:
                            await asyncio.sleep(0.3) 
                    
                    if not success_flag:
                        if not req.get('trade_ref', {}).get('is_closing_initiated', False):
                            req['trade_ref']['is_closing_initiated'] = True
                            req['trade_ref']['closing_timestamp'] = time.time()
                            shared_mem.sync_to_redis()
                            await add_log(f"🚨 CRITICAL: Failed to place {display_name} on {sym} after 10 retries. Force Squaring Off! 🚨", target_user=req.get('user'), type_icon="🔥", color="#ff0000")
                            asyncio.create_task(force_close_trade_bg(sym, req['api_key'], req['api_secret'], req.get('user'), qty, req['side'], "SL Placement Failed", is_paper))

                tp_tasks = [t for t in tasks if t.get('type') == 'tp']
                tp_tasks_sorted = sorted(tp_tasks, key=lambda x: int(x.get('target_name').replace('TP', '')))
                for tp_req in tp_tasks_sorted:
                    tp_req['side'] = "buy" if tp_req['trade_ref']['side'] == "sell" else "sell"
                    display_name = tp_req.get('target_name', 'TP')
                    sym = tp_req.get('sym', '')
                    qty = tp_req.get('qty', 0)
                    is_paper = tp_req.get('is_paper', False)
                    
                    for attempt in range(10): 
                        if is_paper:
                            res = {"success": True, "order_id": f"PAPER_TP_{int(time.time()*1000)}"}
                        else:
                            res = await async_place_limit_profit_target(session, tp_req['user'], sym, qty, tp_req['side'], tp_req['price'], tp_req['api_key'], tp_req['api_secret'], is_paper)
                        
                        if isinstance(res, dict) and res.get("success"):
                            if 'trade_ref' in tp_req and 'target_key' in tp_req:
                                tp_req['trade_ref'][tp_req['target_key']] = res["order_id"]
                                shared_mem.sync_to_redis()
                            await add_log(f"✅ Exchange Placed [{display_name}] (LIMIT) for {sym} @ ${tp_req.get('price')} | Qty: {qty}", target_user=tp_req.get('user'), type_icon="🎯", color="#10b981")
                            await asyncio.sleep(0.2) 
                            break
                        else: 
                            await asyncio.sleep(0.3) 
        except Exception: 
            pass
        finally:
            for t in locked_trades_batch: 
                t['is_working'] = False

    async def quick_qty_check(sym, user, api_key, api_secret, cache_key, is_paper):
        if is_paper: return
        try:
            conn = aiohttp.TCPConnector(family=socket.AF_INET)
            async with aiohttp.ClientSession(connector=conn) as session:
                qty = await async_get_open_position_qty(session, sym, api_key, api_secret)
                if qty is not None: 
                    LIVE_QTY_CACHE[cache_key] = qty
        except Exception: 
            pass

    while True:
        try:
            current_time = time.time()
            current_minute = int(current_time // 60)
            seconds_past_minute = current_time % 60
            
            symbols = ["BTCUSD", "ETHUSD", "XAUTUSD"] 
            batch_target_tasks = []
            locked_trades = []
            
            for sym in symbols:
                async with shared_mem.lock:
                    live_price = shared_mem.ticker_feeds.get(sym, {}).get("ltp", 0.0)
                    has_trades = sym in shared_mem.active_trades
                
                if not live_price or not has_trades: 
                    continue
                total_pnl = 0.0

                async with shared_mem.lock: 
                    user_keys = list(shared_mem.active_trades[sym].keys())

                for user in user_keys:
                    async with shared_mem.lock: 
                        u_db = shared_mem.users_db.get(user)
                    if not u_db: continue
                    
                    is_paper = u_db.get('is_paper_trading', False)
                    dec_key, dec_sec = decode_key(u_db.get('api_key', '')), decode_key(u_db.get('api_secret', ''))
                    
                    if not is_paper and (not dec_key or not dec_sec):
                        async with shared_mem.lock:
                            if sym in shared_mem.active_trades and user in shared_mem.active_trades[sym]:
                                shared_mem.active_trades[sym][user] = []
                                shared_mem.last_triggered_setup_info[sym] = {"entry": "-", "sl": "-", "t1": "-", "t2": "-", "status": "⏳ **SCANNING FOR SETUPS...**", "live_pnl": 0.0}
                        shared_mem.sync_to_redis()
                        continue

                    async with shared_mem.lock: 
                        trades_list = shared_mem.active_trades[sym][user]
                    
                    for trade in list(trades_list):
                        calc_pnl = 0.0
                        if trade['is_triggered']:
                            mult = 1 if trade['side'] == 'buy' else -1
                            contract_multiplier = CONTRACT_MULTIPLIERS.get(sym, 100.0)
                            real_coin_qty = trade['qty'] / contract_multiplier
                            
                            calc_pnl = round((live_price - trade['entry_price']) * mult * real_coin_qty, 2)
                        
                        async with shared_mem.lock:
                            trade['live_pnl'] = calc_pnl
                            total_pnl += calc_pnl

                        if 'local_cross_time' not in trade: trade['local_cross_time'] = 0
                        price_crossed_entry = (trade['side'] == 'buy' and live_price >= trade['entry_price']) or (trade['side'] == 'sell' and live_price <= trade['entry_price'])
                        if price_crossed_entry and trade['local_cross_time'] == 0: trade['local_cross_time'] = time.time()

                        cache_key = f"{sym}_{user}"
                        ex_qty = LIVE_QTY_CACHE.get(cache_key)
                        
                        if is_paper and price_crossed_entry:
                            ex_qty = trade['qty']

                        if ex_qty is not None and ex_qty > 0:
                            trade['exchange_seen'] = True

                        if (price_crossed_entry or trade['local_cross_time'] > 0 or trade['is_triggered']):
                            last_check = trade.get('last_api_qty_check', 0)
                            if time.time() - last_check > 2.5: 
                                trade['last_api_qty_check'] = time.time()
                                asyncio.create_task(quick_qty_check(sym, user, dec_key, dec_sec, cache_key, is_paper))

                        if not trade['is_triggered']:
                            if is_paper:
                                exchange_confirmed = True
                                ex_qty = trade['qty']
                                trade['exchange_seen'] = True
                            else:
                                exchange_confirmed = (ex_qty is not None and ex_qty > 0)

                            if price_crossed_entry and not exchange_confirmed and trade['local_cross_time'] > 0:
                                if not trade.get('cross_log_sent'):
                                    trade['cross_log_sent'] = True
                                    asyncio.create_task(add_log(f"⏳ Price crossed Entry for {sym}. Verifying exchange Fill & Margin...", target_user=user, type_icon="⏳", color="#f59e0b"))

                                time_waited = time.time() - trade['local_cross_time']
                                if time_waited > 5 and not trade.get('cancel_initiated'):
                                    hard_qty = await asyncio.to_thread(get_open_position_qty_sync, sym, dec_key, dec_sec)
                                    if hard_qty and hard_qty > 0:
                                        exchange_confirmed = True
                                        ex_qty = hard_qty
                                        trade['exchange_seen'] = True
                                        await add_log(f"🔄 Network Lag Recovered! Found LIVE position on {sym} via REST API.", target_user=user, type_icon="🔍", color="#38bdf8")

                            if exchange_confirmed and not trade.get('cancel_initiated'):
                                trade['is_triggered'] = True
                                
                                if not is_paper:
                                    try:
                                        pos_data = await asyncio.to_thread(send_signed_request_sync, "GET", "/v2/positions/margined", dec_key, dec_sec)
                                        if pos_data and pos_data.get("success"):
                                            for p in pos_data.get("result", []):
                                                if sym in p.get("product_symbol", ""):
                                                    fetched_entry = float(p.get("entry_price", 0.0))
                                                    if fetched_entry > 0 and trade['entry_price'] != fetched_entry:
                                                        trade['entry_price'] = fetched_entry
                                                        await add_log(f"🔄 Real Execution Price Synced! Entry updated to ${fetched_entry:,.2f}", target_user=user, type_icon="⚡", color="#38bdf8")
                                                    break
                                    except Exception: pass

                                trade['is_working'] = True 
                                if trade not in locked_trades: locked_trades.append(trade)
                                trade['trigger_time'] = time.time()
                                trade['exchange_ui_updated'] = True 
                                trade['exchange_seen'] = True
                                
                                async with shared_mem.lock:
                                    lbl_fill = "REAL FILL" if not is_paper else "PAPER"
                                    shared_mem.last_triggered_setup_info[sym]["entry"] = f"${trade['entry_price']:,.2f} ({lbl_fill})"
                                    shared_mem.last_triggered_setup_info[sym]["sl"] = f"${trade['sl']:,.2f} (PLACED)"
                                    shared_mem.last_triggered_setup_info[sym]["status"] = f"🟢 **{trade['strategy']} LIVE**"
                                
                                shared_mem.sync_to_redis()
                                lbl_log = "(PAPER)" if is_paper else ""
                                await add_log(f"⚡ Order Filled {lbl_log}! Triggered ENTRY for {sym} | Qty: {trade['qty']}. Sending SL immediately.", target_user=user, type_icon="🛡️", color="#10b981")
                                
                                opposite_side = "sell" if trade['side'] == 'buy' else 'buy'
                                batch_target_tasks.append({'type': 'sl', 'target_name': 'SL', 'user': user, 'sym': sym, 'qty': trade['qty'], 'side': opposite_side, 'price': trade['sl'], 'api_key': dec_key, 'api_secret': dec_sec, 'trade_ref': trade, 'target_key': 'exchange_sl_id', 'is_paper': is_paper})
                                continue
                            
                            is_sl_breached_pre_entry = (trade['side'] == 'buy' and live_price <= trade['initial_sl']) or (trade['side'] == 'sell' and live_price >= trade['initial_sl'])
                            is_pure_pre_entry_fail = is_sl_breached_pre_entry and trade['local_cross_time'] == 0
                            
                            if is_pure_pre_entry_fail and not trade.get('cancel_initiated') and not exchange_confirmed:
                                hard_qty = 0 if is_paper else await asyncio.to_thread(get_open_position_qty_sync, sym, dec_key, dec_sec)
                                if hard_qty and hard_qty > 0:
                                    LIVE_QTY_CACHE[cache_key] = hard_qty
                                    trade['local_cross_time'] = time.time()
                                    await add_log(f"⚡ Fast Wick Detected! Trade actually filled for {sym}. Switching to LIVE.", target_user=user, type_icon="🔍", color="#38bdf8")
                                    continue
                                else:
                                    trade['cancel_initiated'] = True
                                    trade['cancel_timestamp'] = time.time()
                                    if trade.get('entry_order_id'): 
                                        batch_target_tasks.append({'type': 'cancel', 'user': user, 'order_id': trade['entry_order_id'], 'sym': sym, 'api_key': dec_key, 'api_secret': dec_sec, 'is_paper': is_paper})
                                    asyncio.create_task(cancel_orders_bg(sym, dec_key, dec_sec, trade, user, is_paper))
                                    
                                    await add_log(f"🚨 Pre-Entry SL Hit for {sym} @ ${live_price:,.2f}. Pending entry canceled! 🚨", target_user=user, type_icon="⚠️", color="#ff0000")
                                    
                                    async with shared_mem.lock:
                                        shared_mem.trade_cooldowns[sym] = time.time()
                                    shared_mem.sync_to_redis()
                                
                            elif trade['local_cross_time'] > 0 and not exchange_confirmed and not trade.get('cancel_initiated'):
                                if time.time() - trade['local_cross_time'] > 60:
                                    final_check_qty = 0 if is_paper else await asyncio.to_thread(get_open_position_qty_sync, sym, dec_key, dec_sec)
                                    if final_check_qty and final_check_qty > 0:
                                        await add_log(f"⚠️ Avoided Fatal Desync! Position actually exists for {sym}. Forcing SL.", target_user=user, type_icon="⚠️", color="#f59e0b")
                                        trade['exchange_seen'] = True
                                        trade['is_triggered'] = True
                                        opposite_side = "sell" if trade['side'] == 'buy' else 'buy'
                                        batch_target_tasks.append({'type': 'sl', 'target_name': 'SL', 'user': user, 'sym': sym, 'qty': trade['qty'], 'side': opposite_side, 'price': trade['sl'], 'api_key': dec_key, 'api_secret': dec_sec, 'trade_ref': trade, 'target_key': 'exchange_sl_id', 'is_paper': is_paper})
                                    else:
                                        trade['cancel_initiated'] = True
                                        trade['cancel_timestamp'] = time.time()
                                        if trade.get('entry_order_id'): batch_target_tasks.append({'type': 'cancel', 'user': user, 'order_id': trade['entry_order_id'], 'sym': sym, 'api_key': dec_key, 'api_secret': dec_sec, 'is_paper': is_paper})
                                        asyncio.create_task(cancel_orders_bg(sym, dec_key, dec_sec, trade, user, is_paper))
                                        await add_log(f"⚠️ Order didn't fill on {sym} (Likely Insufficient Margin). Cancelling.", target_user=user, type_icon="⚠️", color="#f59e0b")
                                        
                                        async with shared_mem.lock:
                                            shared_mem.trade_cooldowns[sym] = time.time()
                                        shared_mem.sync_to_redis()
                            
                            if trade.get('cancel_initiated') and (time.time() - trade.get('cancel_timestamp', 0) > 4):
                                async with shared_mem.lock:
                                    if trade in trades_list: trades_list.remove(trade)
                                    shared_mem.last_triggered_setup_info[sym]["entry"] = "-"
                                    shared_mem.last_triggered_setup_info[sym]["sl"] = "-"
                                    shared_mem.last_triggered_setup_info[sym]["status"] = "❌ CANCELED (NO FILL / SL HIT)"
                                shared_mem.sync_to_redis()
                                await add_log(f"❌ Order securely removed for {sym}.", target_user=user, type_icon="❌", color="#ef4444")
                            continue

                        if trade['is_triggered']:
                            if trade.get('is_working', False): continue
                            time_since_trigger = time.time() - trade.get('trigger_time', 0)
                            opposite_side = "sell" if trade['side'] == 'buy' else 'buy'
                            
                            is_sl_skipped = False
                            sl_gap = 30.0 if "BTC" in sym else (5.0 if "XAUT" in sym else 3.0)
                            if trade['side'] == 'buy' and live_price <= (trade['sl'] - sl_gap):
                                is_sl_skipped = True
                            elif trade['side'] == 'sell' and live_price >= (trade['sl'] + sl_gap):
                                is_sl_skipped = True

                            if is_sl_skipped and not trade.get('is_closing_initiated'):
                                trade['is_closing_initiated'] = True
                                trade['closing_timestamp'] = time.time()
                                await add_log(f"💥 SL SKIPPED due to Gap! Triggering Emergency Market Close for {sym}.", target_user=user, type_icon="💥", color="#ef4444")
                                asyncio.create_task(force_close_trade_bg(sym, dec_key, dec_sec, user, trade['qty'], opposite_side, "SL SKIPPED ERROR", is_paper))
                                continue
                            
                            if is_paper and trade['live_pnl'] != 0:
                                is_sl_hit = (trade['side'] == 'buy' and live_price <= trade['sl']) or (trade['side'] == 'sell' and live_price >= trade['sl'])
                                if is_sl_hit:
                                    ex_qty = 0
                                    mult = 1 if trade['side'] == 'buy' else -1
                                    contract_multiplier = CONTRACT_MULTIPLIERS.get(sym, 100.0)
                                    real_coin_qty = trade['qty'] / contract_multiplier
                                    trade['live_pnl'] = round((trade['sl'] - trade['entry_price']) * mult * real_coin_qty, 2)

                            if ex_qty == 0:
                                if trade.get('exchange_seen', False):
                                    if trade.get('zero_seen_time', 0) == 0: 
                                        trade['zero_seen_time'] = time.time() 
                                    elif time.time() - trade['zero_seen_time'] > 2 and time_since_trigger > 3:
                                        if not trade.get('is_closing_initiated'):
                                            trade['is_closing_initiated'] = True
                                            trade['closing_timestamp'] = time.time() 
                                            asyncio.create_task(cancel_orders_bg(sym, dec_key, dec_sec, trade, user, is_paper))
                                            
                                            realized = trade.get('live_pnl', 0.0)
                                            
                                            # 🔥 BULLETPROOF SAVE LOGIC 🔥
                                            if realized < 0:
                                                await add_log(f"🚨 🚨 [STOP LOSS HIT] for {sym}! Position closed in LOSS. 🚨 🚨", target_user=user, type_icon="🛑", color="#ff0000")
                                            else:
                                                if trade['qty'] < 4:
                                                    await add_log(f"✅ [POSITION CLOSED] 0 Qty detected on {sym} (Manual/SL).", target_user=user, type_icon="🏁", color="#10b981")
                                                else:
                                                    await add_log(f"🟢 🟢 [PROFIT TARGET HIT] for {sym}! Position closed in PROFIT. 🟢 🟢", target_user=user, type_icon="💸", color="#00ff00")
                                            
                                            user_gemini_key = ""
                                            updates = {}
                                            
                                            async with shared_mem.lock:
                                                u_db_ref = shared_mem.users_db.get(user, {})
                                                user_gemini_key = decode_key(u_db_ref.get("gemini_api_key", ""))
                                                if is_paper:
                                                    u_db_ref['paper_realized_pnl'] = u_db_ref.get('paper_realized_pnl', 0.0) + realized
                                                    updates['paper_realized_pnl'] = u_db_ref['paper_realized_pnl']
                                                else:
                                                    u_db_ref['total_realized_pnl'] = u_db_ref.get('total_realized_pnl', 0.0) + realized
                                                    updates['total_realized_pnl'] = u_db_ref['total_realized_pnl']
                                                    if u_db_ref.get('subscription_plan') == 'COMMISSION' and realized > 0:
                                                        comm = realized * 0.20
                                                        u_db_ref['pending_commission'] = u_db_ref.get('pending_commission', 0.0) + comm
                                                        updates['pending_commission'] = u_db_ref['pending_commission']
                                                        asyncio.create_task(add_log(f"💰 +${comm:.2f} Commission added to bill.", target_user=user, type_icon="🤑", color="#f59e0b"))
                                            
                                            if updates:
                                                try:
                                                    await asyncio.to_thread(update_user_db_safe, user, updates)
                                                except Exception as e:
                                                    pass

                                            try:
                                                await asyncio.to_thread(save_trade_history_sync, user, sym, trade['strategy'], trade['side'], trade['entry_price'], live_price, realized, is_paper, trade.get('qty', 0.0))
                                                await add_log(f"💾 Trade safely secured in Analytics DB.", target_user=user, type_icon="💾", color="#10b981")
                                            except Exception as e:
                                                await add_log(f"❌ DB Write Error: {e}", target_user=user, type_icon="❌", color="#ef4444")

                                            try:
                                                asyncio.create_task(run_post_trade_autopsy(sym, trade, live_price, realized, shared_mem, add_log, user, user_gemini_key))
                                            except Exception:
                                                pass
                                            
                                            async with shared_mem.lock:
                                                if trade in trades_list: trades_list.remove(trade)
                                                shared_mem.last_triggered_setup_info[sym]["status"] = f"🛑 CLOSED (CONFIRMED FLAT)"
                                                shared_mem.last_triggered_setup_info[sym]["entry"] = "-"
                                                shared_mem.last_triggered_setup_info[sym]["sl"] = "-"
                                                shared_mem.last_triggered_setup_info[sym]["t1"] = "-"
                                                shared_mem.last_triggered_setup_info[sym]["t2"] = "-"
                                                shared_mem.trade_cooldowns[sym] = time.time()
                                            shared_mem.sync_to_redis()
                                            continue
                                else:
                                    if time_since_trigger > 60:
                                        if not trade.get('is_closing_initiated'):
                                            trade['is_closing_initiated'] = True
                                            trade['closing_timestamp'] = time.time() 
                                            asyncio.create_task(cancel_orders_bg(sym, dec_key, dec_sec, trade, user, is_paper))
                                            await add_log(f"⚠️ Exchange didn't confirm position for {sym}. Clearing setup.", target_user=user, type_icon="⚠️", color="#f59e0b")
                                            async with shared_mem.lock:
                                                if trade in trades_list: trades_list.remove(trade)
                                                shared_mem.last_triggered_setup_info[sym]["status"] = f"🛑 CLOSED (CONFIRMED FLAT)"
                                                shared_mem.last_triggered_setup_info[sym]["entry"] = "-"
                                                shared_mem.last_triggered_setup_info[sym]["sl"] = "-"
                                                shared_mem.last_triggered_setup_info[sym]["t1"] = "-"
                                                shared_mem.last_triggered_setup_info[sym]["t2"] = "-"
                                                shared_mem.trade_cooldowns[sym] = time.time()
                                            shared_mem.sync_to_redis()
                                        continue 
                            else: trade['zero_seen_time'] = 0 

                            is_closing_timeout = trade.get('is_closing_initiated') and (time.time() - trade.get('closing_timestamp', time.time()) > 6)
                            if is_closing_timeout:
                                asyncio.create_task(cancel_orders_bg(sym, dec_key, dec_sec, trade, user, is_paper))
                                async with shared_mem.lock:
                                    if trade in trades_list: trades_list.remove(trade)
                                    shared_mem.last_triggered_setup_info[sym]["status"] = f"🛑 CLOSED (CONFIRMED FLAT)"
                                    shared_mem.last_triggered_setup_info[sym]["entry"] = "-"
                                    shared_mem.last_triggered_setup_info[sym]["sl"] = "-"
                                    shared_mem.last_triggered_setup_info[sym]["t1"] = "-"
                                    shared_mem.last_triggered_setup_info[sym]["t2"] = "-"
                                    shared_mem.trade_cooldowns[sym] = time.time()
                                shared_mem.sync_to_redis()
                                continue
                            
                            if trade.get('is_closing_initiated'): continue

                            if trade['qty'] < 4: q_t1, q_t2, q_t21 = 0, 0, trade['qty']
                            else:
                                q_t1, q_t2 = int(trade['qty'] * 0.50), int(trade['qty'] * 0.25)
                                q_t21 = trade['qty'] - q_t1 - q_t2

                            if trade['current_stage'] == 0 and time_since_trigger >= 3.0 and q_t1 > 0 and not trade.get('exchange_t1_id') and not trade.get('is_working', False):
                                trade['is_working'] = True
                                if trade not in locked_trades: locked_trades.append(trade)
                                batch_target_tasks.append({'type': 'tp', 'target_name': 'TP1', 'user': user, 'sym': sym, 'qty': q_t1, 'side': opposite_side, 'price': trade['targets'][1], 'api_key': dec_key, 'api_secret': dec_sec, 'trade_ref': trade, 'target_key': 'exchange_t1_id', 'is_paper': is_paper})
                                continue 

                            current_high_target_hit = trade['current_stage']
                            for target_idx in range(current_high_target_hit + 1, 22):
                                target_price_level = trade['targets'][target_idx]
                                is_target_passed = (trade['side'] == 'buy' and live_price >= target_price_level) or (trade['side'] == 'sell' and live_price <= target_price_level)
                                
                                exp_qty_after_t1 = trade['qty'] - q_t1
                                exp_qty_after_t2 = trade['qty'] - q_t1 - q_t2
                                is_qty_dropped = False
                                
                                if not is_paper and time_since_trigger > 5 and ex_qty is not None and trade['qty'] > 1:
                                    if target_idx == 1 and 0 < ex_qty <= exp_qty_after_t1 and q_t1 > 0: is_qty_dropped = True
                                    elif target_idx == 2 and 0 < ex_qty <= exp_qty_after_t2 and q_t2 > 0: is_qty_dropped = True
                                
                                if (is_target_passed or is_qty_dropped) and not trade.get('is_working', False):
                                    trade['current_stage'] = target_idx
                                    trade['is_working'] = True 
                                    if trade not in locked_trades: locked_trades.append(trade)
                                    
                                    updated_live_qty = ex_qty if is_qty_dropped else (exp_qty_after_t1 if target_idx == 1 else exp_qty_after_t2)
                                    if updated_live_qty is None: updated_live_qty = exp_qty_after_t1 if target_idx == 1 else exp_qty_after_t2 

                                    reason_str = "QTY DROPPED" if is_qty_dropped else "PRICE HIT"
                                    
                                    if target_idx == 1:
                                        trade['sl'] = trade['entry_price']  
                                        if q_t1 > 0:
                                            status_str = f"🎯 **{trade['strategy']} TA1 HIT (SL @ COST)**"
                                            await add_log(f"🟢 🟢 [TARGET 1 HIT] ({reason_str})! Booked Qty: {q_t1}. SL Trailed @ ${trade['sl']} | Rem Qty: {updated_live_qty} 🟢 🟢", target_user=user, type_icon="💸", color="#00ff00")
                                            if q_t2 > 0 and not trade.get('exchange_t2_id'):
                                                batch_target_tasks.append({'type': 'tp', 'target_name': 'TP2', 'user': user, 'sym': sym, 'qty': q_t2, 'side': opposite_side, 'price': trade['targets'][2], 'api_key': dec_key, 'api_secret': dec_sec, 'trade_ref': trade, 'target_key': 'exchange_t2_id', 'is_paper': is_paper})
                                        else:
                                            status_str = f"🔄 **{trade['strategy']} TA1 PASSED (SL @ COST)**"
                                            await add_log(f"🔄 **Target 1 Passed!** SL Trailed to Cost @ ${trade['sl']} | Rem Qty: {updated_live_qty}", target_user=user, type_icon="🔄", color="#38bdf8")
                                            
                                    elif target_idx == 2:
                                        trade['sl'] = trade['targets'][1]   
                                        if q_t2 > 0:
                                            status_str = f"🎯 **{trade['strategy']} TA2 HIT (SL @ TA1)**"
                                            await add_log(f"🟢 🟢 [TARGET 2 HIT] ({reason_str})! Booked Qty: {q_t2}. SL Trailed @ ${trade['sl']} | Rem Qty: {updated_live_qty} 🟢 🟢", target_user=user, type_icon="💸", color="#00ff00")
                                            if q_t21 > 0 and not trade.get('exchange_t21_id'):
                                                batch_target_tasks.append({'type': 'tp', 'target_name': 'TP21', 'user': user, 'sym': sym, 'qty': q_t21, 'side': opposite_side, 'price': trade['targets'][21], 'api_key': dec_key, 'api_secret': dec_sec, 'trade_ref': trade, 'target_key': 'exchange_t21_id', 'is_paper': is_paper})
                                        else:
                                            status_str = f"🔄 **{trade['strategy']} TA2 PASSED (SL @ TA1)**"
                                            await add_log(f"🔄 **Target 2 Passed!** SL Trailed @ ${trade['sl']} | Rem Qty: {updated_live_qty}", target_user=user, type_icon="🔄", color="#38bdf8")
                                            
                                    else:
                                        trade['sl'] = trade['targets'][target_idx - 1]
                                        status_str = f"🔄 **{trade['strategy']} TA{target_idx} HIT (SL TRAILED)**"
                                        await add_log(f"🔄 **Target {target_idx} Passed!** SL Trailed @ ${trade['sl']} | Rem Qty: {updated_live_qty}", target_user=user, type_icon="🔄", color="#38bdf8")
                                    
                                    if updated_live_qty > 0:
                                        if trade.get('exchange_sl_id'):
                                            batch_target_tasks.append({'type': 'amend_sl', 'target_name': 'TRAILING_SL', 'user': user, 'sym': sym, 'qty': updated_live_qty, 'side': opposite_side, 'price': trade['sl'], 'api_key': dec_key, 'api_secret': dec_sec, 'trade_ref': trade, 'target_key': 'exchange_sl_id', 'order_id': trade['exchange_sl_id'], 'is_paper': is_paper})
                                        else:
                                            batch_target_tasks.append({'type': 'trailing_sl', 'target_name': 'TRAILING_SL', 'user': user, 'sym': sym, 'qty': updated_live_qty, 'side': opposite_side, 'price': trade['sl'], 'api_key': dec_key, 'api_secret': dec_sec, 'trade_ref': trade, 'target_key': 'exchange_sl_id', 'is_paper': is_paper})
                                    
                                    async with shared_mem.lock:
                                        shared_mem.last_triggered_setup_info[sym]["sl"] = f"${trade['sl']:,.2f} (TRAILED)"
                                        shared_mem.last_triggered_setup_info[sym]["status"] = status_str
                                    shared_mem.sync_to_redis()
                                    
                                    if target_idx == 21:
                                        trade['is_closing_initiated'] = True
                                        trade['closing_timestamp'] = time.time()
                                        shared_mem.sync_to_redis()
                                        opposite_side = "sell" if trade['side'] == 'buy' else "buy"
                                        asyncio.create_task(force_close_trade_bg(sym, dec_key, dec_sec, user, trade['qty'], opposite_side, "MAX TARGET 21 REACHED! Flattening", is_paper))
                                    break 
                
                async with shared_mem.lock: 
                    shared_mem.last_triggered_setup_info[sym]["live_pnl"] = total_pnl

            if batch_target_tasks: 
                asyncio.create_task(_handle_targets_and_sl(batch_target_tasks, locked_trades))
            
            # 🔥 MTF LOGIC ENGINE UPDATE 🔥
            is_1m_close = (current_minute > last_candle_minute) and (seconds_past_minute >= 0.15)
            is_3m_close = is_1m_close and (current_minute % 3 == 0)
            
            if is_1m_close:
                last_candle_minute = current_minute 

                for sym in symbols:
                    async with shared_mem.lock:
                        has_active = False
                        if sym in shared_mem.active_trades:
                            for u, t_list in shared_mem.active_trades[sym].items():
                                if len(t_list) > 0:
                                    has_active = True
                                    break
                        if not has_active:
                            shared_mem.last_triggered_setup_info[sym] = {"entry": "-", "sl": "-", "t1": "-", "t2": "-", "status": "⏳ **SCANNING FOR SETUPS...**", "live_pnl": 0.0}
                    shared_mem.sync_to_redis()
                
                for sym in symbols:
                    async with shared_mem.lock:
                        last_closed_time = shared_mem.trade_cooldowns.get(sym, 0)
                    if time.time() - last_closed_time < 120:
                        continue

                    live_price = 0.0
                    async with shared_mem.lock: 
                        live_price = shared_mem.ticker_feeds.get(sym, {}).get("ltp", 0.0)

                    if live_price > 0:
                        signal_data_1m = None
                        signal_data_3m = None
                        
                        try:
                            signal_data_1m = await async_get_signal(sym, live_price, tf_mode="1m")
                        except Exception as e:
                            print(f"Technical signal 1m fetch error: {e}")
                            
                        if is_3m_close:
                            try:
                                signal_data_3m = await async_get_signal(sym, live_price, tf_mode="3m")
                            except Exception as e:
                                print(f"Technical signal 3m fetch error: {e}")
                        
                        test_data = None
                        try:
                            test_data = await async_get_test_signal(sym, live_price)
                        except Exception as e:
                            pass

                        signals_to_process = []
                        if signal_data_1m and signal_data_1m.get("s_key", "") != "":
                            signals_to_process.append((signal_data_1m, "1m"))
                        if signal_data_3m and signal_data_3m.get("s_key", "") != "":
                            signals_to_process.append((signal_data_3m, "3m"))
                            
                        if len(signals_to_process) == 0 and test_data and test_data.get("s_key", "") != "":
                            signals_to_process.append((test_data, "1m"))
                            if is_3m_close:
                                signals_to_process.append((test_data, "3m"))
                        
                        for signal_data, tf_mode_for_sig in signals_to_process:
                            async with shared_mem.lock:
                                shared_mem.ticker_feeds[sym]["rsi_1m"] = signal_data.get("rsi_1m", 0)
                                shared_mem.ticker_feeds[sym]["rsi_5m"] = signal_data.get("rsi_5m", 0)
                                shared_mem.ticker_feeds[sym]["rsi_15m"] = signal_data.get("rsi_15m", 0)
                            
                            s_key = signal_data.get("s_key", "")
                            side = signal_data.get("side", "")
                            raw_entry = signal_data.get("raw_entry", 0.0)
                            raw_sl = signal_data.get("raw_sl", 0.0)
                            c_time = signal_data.get("c_time", 0)

                            async with shared_mem.lock: 
                                already_ordered = sym in shared_mem.ordered_candles and shared_mem.ordered_candles[sym] == f"{c_time}_{tf_mode_for_sig}"
                                
                            if not already_ordered:
                                if s_key != "":
                                    async with shared_mem.lock:
                                        ai_score = shared_mem.ai_sentiment.get("score", 0)

                                    if side == "buy" and ai_score < -30:
                                        await add_log(f"🛡️ AI VETO: Blocked [{s_key}] BUY on {sym} due to Bearish Sentiment ({ai_score})", target_user="ALL", type_icon="🛑", color="#ef4444")
                                        continue

                                    if side == "sell" and ai_score > 30:
                                        await add_log(f"🛡️ AI VETO: Blocked [{s_key}] SELL on {sym} due to Bullish Sentiment ({ai_score})", target_user="ALL", type_icon="🛑", color="#ef4444")
                                        continue

                                    entry = round(raw_entry * 2) / 2 if sym == "BTCUSD" else round(raw_entry * 20) / 20
                                    sl = round(raw_sl * 2) / 2 if sym == "BTCUSD" else round(raw_sl * 20) / 20
                                    risk = abs(entry - sl)
                                    if risk > 0:
                                        async with shared_mem.lock:
                                            shared_mem.ordered_candles[sym] = f"{c_time}_{tf_mode_for_sig}"
                                            shared_mem.strategy_metrics.setdefault(s_key, {"triggers": 0})["triggers"] += 1
                                            current_users_snapshot = shared_mem.users_db.copy()
                                        
                                        target_mesh = {}
                                        for i in range(1, 22):
                                            target_price = entry + (i * risk) if side == "buy" else entry - (i * risk)
                                            target_mesh[i] = round(target_price * 2) / 2 if sym == "BTCUSD" else round(target_price * 20) / 20

                                        async with shared_mem.lock: 
                                            shared_mem.last_triggered_setup_info[sym] = {"entry": f"${entry:,.2f} (PENDING)", "sl": f"${sl:,.2f} (PENDING)", "t1": f"${target_mesh[1]:,.2f}", "t2": f"${target_mesh[2]:,.2f}", "status": f"⏳ **{s_key} DETECTED ({tf_mode_for_sig})**", "live_pnl": 0.0}
                                        shared_mem.sync_to_redis()
                                        await add_log(f"🔔 Global Signal Detected: [{s_key}] on {sym} ({tf_mode_for_sig} mode)", target_user="ALL", type_icon="🔔", color="#38bdf8")

                                        eligible_users_batch = []
                                        
                                        for user, u_db in current_users_snapshot.items():
                                            if not u_db.get("active", True) or not u_db.get("is_running", False): continue
                                            if not u_db.get("symbol_switches", {"BTCUSD": True, "ETHUSD": True, "XAUTUSD": True}).get(sym, True): continue 

                                            # 🔥 MTF USER FILTER LOGIC 🔥
                                            user_mode = u_db.get("timeframe_mode", "1m")
                                            is_main_strat = not s_key.startswith("BS-") and not s_key.startswith("TEST")
                                            if is_main_strat and user_mode != tf_mode_for_sig:
                                                continue 

                                            async with shared_mem.lock:
                                                existing_user_trades = shared_mem.active_trades.get(sym, {}).get(user, [])
                                            if len(existing_user_trades) > 0:
                                                continue 
                                            
                                            strat_enabled = u_db.get("strategy_switches", {}).get(s_key, False)
                                            user_plan = u_db.get("subscription_plan", "FREE_TRIAL")
                                            is_premium_strat = not s_key.startswith("BS-")
                                            
                                            if is_premium_strat and user_plan not in ["PRO", "ADVANCED", "VIP", "COMMISSION", "OWNER"] and user.lower() != "yunay":
                                                continue 
                                                
                                            if not strat_enabled: 
                                                continue 
                                            
                                            is_paper = u_db.get('is_paper_trading', False)
                                            dec_k, dec_s = decode_key(u_db.get('api_key')), decode_key(u_db.get('api_secret'))
                                            if not is_paper and (not dec_k or not dec_s): continue
                                            
                                            if not is_paper:
                                                await asyncio.to_thread(cancel_all_orders_for_symbol, sym, dec_k, dec_s)
                                            
                                            if u_db.get("risk_mode", False): 
                                                base_coins = float(u_db.get("risk_value", 1000.0)) / risk
                                                
                                                # 🔥 AI DYNAMIC LOT SIZING 
                                                if abs(ai_score) >= 70:
                                                    base_coins *= 1.5
                                                elif abs(ai_score) <= 15:
                                                    base_coins *= 0.5
                                                    
                                                if "BTC" in sym:
                                                    u_qty = max(1, math.floor(base_coins * 1000))
                                                elif "ETH" in sym:
                                                    u_qty = max(1, math.floor(base_coins * 100))
                                                elif "XAUT" in sym:
                                                    u_qty = max(1, math.floor(base_coins * 10))
                                                else:
                                                    u_qty = max(1, math.floor(base_coins * 100))
                                            else: 
                                                u_qty = int(u_db.get("btc_qty", 4) if sym == "BTCUSD" else (u_db.get("eth_qty", 4) if sym == "ETHUSD" else u_db.get("xaut_qty", 1)))
                                            
                                            eligible_users_batch.append({'user': user, 'qty': u_qty, 'api_key': dec_k, 'api_secret': dec_s, 'is_paper': is_paper})

                                        if eligible_users_batch:
                                            results = await fire_all_orders_concurrently(eligible_users_batch, sym, side, entry)
                                            for res in results:
                                                user = res.get('user')
                                                if res.get("success"):
                                                    user_qty_match = [u['qty'] for u in eligible_users_batch if u['user'] == user]
                                                    u_qty = user_qty_match[0] if user_qty_match else 0
                                                    
                                                    trade_obj = {
                                                        "strategy": s_key,
                                                        "side": side,
                                                        "entry_price": entry,
                                                        "sl": sl,
                                                        "initial_sl": sl,
                                                        "qty": u_qty,
                                                        "entry_order_id": res.get("order_id"),
                                                        "targets": target_mesh,
                                                        "current_stage": 0,
                                                        "is_triggered": False,
                                                        "is_working": False,
                                                        "live_pnl": 0.0,
                                                        "exchange_seen": False,
                                                        "local_cross_time": 0,
                                                        "trigger_time": 0
                                                    }
                                                    
                                                    async with shared_mem.lock:
                                                        if sym not in shared_mem.active_trades:
                                                            shared_mem.active_trades[sym] = {}
                                                        if user not in shared_mem.active_trades[sym]:
                                                            shared_mem.active_trades[sym][user] = []
                                                        shared_mem.active_trades[sym][user].append(trade_obj)
                                                    
                                                    lbl = "(PAPER)" if u_db.get('is_paper_trading') else ""
                                                    await add_log(f"✅ Pending Order Placed {lbl} for {user} on {sym} ({s_key}) @ ${entry:,.2f} | Qty: {u_qty}", target_user=user, type_icon="🚀", color="#10b981")
                                                else:
                                                    err_msg = res.get('error')
                                                    await add_log(f"❌ Order Failed for {user} on {sym}: {err_msg}", target_user=user, type_icon="❌", color="#ef4444")
                                                    
                                                    if err_msg and ("API Key" in err_msg or "IP Address" in err_msg or "Insufficient" in err_msg):
                                                        async with shared_mem.lock:
                                                            if user in shared_mem.users_db:
                                                                shared_mem.users_db[user]['is_running'] = False
                                                        await asyncio.to_thread(update_user_db_safe, user, {"is_running": False})
                                                        await add_log(f"🛑 Scanner AUTO-STOPPED for {user}. Fix Settings in RMS.", target_user=user, type_icon="🛑", color="#ef4444")
                                            
                                            shared_mem.sync_to_redis()

            await asyncio.sleep(0.2)
        except Exception as e:
            await asyncio.sleep(0.5)
