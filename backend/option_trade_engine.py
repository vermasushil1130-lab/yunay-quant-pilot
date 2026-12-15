# option_trade_engine.py

import asyncio
import aiohttp
import time
import math
import socket
import requests.packages.urllib3.util.connection as urllib3_cn

def allowed_gai_family(): return socket.AF_INET
urllib3_cn.allowed_gai_family = allowed_gai_family

from options_strategy import get_scenario_based_signals
from option_order_manager import async_place_option_entry, async_get_option_position_qty
from components import decode_key, update_user_db_safe

PYRAMID_STATE = {"BTC": {}, "ETH": {}, "XAUT": {}}
TRIGGERED_LEVELS = {"BTC": {}, "ETH": {}, "XAUT": {}}
ACTIVE_OPTION_TRADES = {"BTC": {}, "ETH": {}, "XAUT": {}}

LAST_D1_SIDE = {"BTC": None, "ETH": None, "XAUT": None}

def save_option_history_sync(user, sym, strategy, side, entry, exit_price, pnl, is_paper, qty=0.0):
    from components import SessionLocal, TradeHistory
    import datetime 
    import time as sys_time
    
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
            return
        except Exception as e:
            db.rollback()
            if attempt == 4: pass
            sys_time.sleep(1)
        finally:
            db.close()

async def option_core_execution_engine(mem, log_callback, decode_key):
    global LAST_D1_SIDE
    await log_callback("BSM Options Execution Engine Started 🚀", type_icon="🔥", color="#10b981")

    last_trigger_times = {}
    cleanup_counter = 0

    while True:
        try:
            current_time = time.time()
            cleanup_counter += 1

            if cleanup_counter >= 30:
                cleanup_counter = 0
                async with mem.lock:
                    for opt_sym in list(mem.active_trades.keys()):
                        for u in list(mem.active_trades[opt_sym].keys()):
                            t_list = mem.active_trades[opt_sym][u]
                            if not t_list:
                                del mem.active_trades[opt_sym][u]
                    for coin in ["BTC", "ETH", "XAUT"]:
                        for u in list(ACTIVE_OPTION_TRADES.get(coin, {}).keys()):
                            if not ACTIVE_OPTION_TRADES[coin][u]:
                                for s_key in ["OPTION SELLING CE", "OPTION SELLING PE", "TEST D1 CALL", "TEST D1 PUT"]:
                                    if PYRAMID_STATE.get(coin, {}).get(u, {}).get(s_key, {}).get("total_qty", 0) <= 0:
                                        PYRAMID_STATE[coin][u][s_key]["stage"] = 0

            for coin in ["BTC", "ETH", "XAUT"]: 
                sym = f"{coin}USD"
                
                async with mem.lock:
                    live_price = mem.ticker_feeds.get(sym, {}).get("ltp", 0.0)
                    coin_data = mem.option_chain_data.get(coin, {})
                    users_db = mem.users_db.copy()

                if live_price == 0 or not coin_data or not coin_data.get("expiries"):
                    continue

                # Live PnL Update Block (Global Chain List ke bajaaye specific symbol format check karenge)
                async with mem.lock:
                    for opt_sym, users_dict in mem.active_trades.items():
                        if isinstance(opt_sym, str) and f"-{coin}-" in opt_sym:
                            try:
                                opt_expiry = opt_sym.split("-")[3]
                                chain_list = coin_data.get("chain_data", {}).get(opt_expiry, [])
                            except IndexError:
                                continue
                                
                            is_ce = opt_sym.startswith("C-")
                            curr_opt_price = 0.0
                            for item in chain_list:
                                sym_key = "ce_symbol" if is_ce else "pe_symbol"
                                ltp_key = "ce_ltp" if is_ce else "pe_ltp"
                                if item.get(sym_key) == opt_sym:
                                    curr_opt_price = float(item.get(ltp_key, 0))
                                    break
                            
                            if curr_opt_price > 0:
                                for u, t_list in users_dict.items():
                                    for t in t_list:
                                        if t.get("is_triggered"):
                                            entry_p = float(t.get("entry_price", 0))
                                            qty = float(t.get("qty", 0))
                                            side = t.get("side", "buy")
                                            
                                            if side == "sell":
                                                t["live_pnl"] = round((entry_p - curr_opt_price) * qty, 2)
                                            else:
                                                t["live_pnl"] = round((curr_opt_price - entry_p) * qty, 2)

                conn = aiohttp.TCPConnector(family=socket.AF_INET)
                async with aiohttp.ClientSession(connector=conn) as session:
                    
                    for user, trades in ACTIVE_OPTION_TRADES.get(coin, {}).items():
                        for trade in list(trades):
                            if "sl_spot" not in trade: continue
                            
                            sl_spot = trade["sl_spot"]
                            tp1_spot = trade.get("tp1_spot", 0)
                            tp2_spot = trade.get("tp2_spot", 0)
                            trade_dir = trade["trade_dir"] 
                            opt_symbol = trade["opt_symbol"]
                            qty = trade["qty"]
                            entry_price = trade["entry_price"]
                            stage = trade.get("stage", 0)
                            is_paper = trade["is_paper"]
                            strat_name = trade["strategy"]
                            gap = trade.get("gap", 0.0) # NEW GAP
                            
                            # Expiry and Chain Check for PnL & Triggers
                            try:
                                opt_expiry = opt_symbol.split("-")[3]
                                chain_list = coin_data.get("chain_data", {}).get(opt_expiry, [])
                            except IndexError:
                                continue

                            # Live Option LTP fetch karein chain se
                            curr_opt_price = 0.0
                            is_ce_sym = opt_symbol.startswith("C-")
                            for item in chain_list:
                                sk = "ce_symbol" if is_ce_sym else "pe_symbol"
                                lk = "ce_ltp" if is_ce_sym else "pe_ltp"
                                if item.get(sk) == opt_symbol:
                                    curr_opt_price = float(item.get(lk, 0))
                                    break
                                    
                            sl_hit = (trade_dir == "buy" and live_price <= sl_spot) or (trade_dir == "sell" and live_price >= sl_spot)
                            tp1_hit = False
                            if stage == 0 and tp1_spot > 0:
                                tp1_hit = (trade_dir == "buy" and live_price >= tp1_spot) or (trade_dir == "sell" and live_price <= tp1_spot)
                            tp2_hit = False
                            if stage >= 1 and tp2_spot > 0:
                                tp2_hit = (trade_dir == "buy" and live_price >= tp2_spot) or (trade_dir == "sell" and live_price <= tp2_spot)

                            # --- PREMIUM GAP INTEGRATION FOR SCENARIO 1-6 ---
                            if gap > 0 and curr_opt_price > 0:
                                if trade_dir == "buy":
                                    if curr_opt_price <= (entry_price - gap): sl_hit = True
                                    if stage == 0 and curr_opt_price >= (entry_price + (gap * 1.00)): tp1_hit = True
                                    if stage >= 1 and curr_opt_price >= (entry_price + (gap * 2.00)): tp2_hit = True
                                elif trade_dir == "sell":
                                    if curr_opt_price >= (entry_price + gap): sl_hit = True
                                    if stage == 0 and curr_opt_price <= (entry_price - (gap * 1.00)): tp1_hit = True
                                    if stage >= 1 and curr_opt_price <= (entry_price - (gap * 2.00)): tp2_hit = True

                            if sl_hit or tp1_hit or tp2_hit:
                                u_db_ref = users_db.get(user, {})
                                dec_k, dec_s = decode_key(u_db_ref.get('api_key')), decode_key(u_db_ref.get('api_secret'))
                                
                                close_qty = qty
                                if tp1_hit and not sl_hit and not tp2_hit:
                                    close_qty = max(1, int(qty / 2)) 
                                    
                                exit_side = "sell" if trade_dir == "buy" else "buy"
                                success = False
                                
                                if is_paper: 
                                    success = True
                                elif dec_k and dec_s:
                                    res = await async_place_option_entry(session, user, opt_symbol, close_qty, exit_side, dec_k, dec_s)
                                    if res and res.get("success"): success = True
                                    
                                if success:
                                    if curr_opt_price <= 0:
                                        for item in chain_list:
                                            sk = "ce_symbol" if is_ce_sym else "pe_symbol"
                                            lk = "ce_ltp" if is_ce_sym else "pe_ltp"
                                            if item.get(sk) == opt_symbol:
                                                curr_opt_price = float(item.get(lk, 0))
                                                break

                                    pnl = round((curr_opt_price - entry_price) * close_qty, 2) if trade_dir == "buy" else round((entry_price - curr_opt_price) * close_qty, 2)
                                    lbl = "(PAPER)" if is_paper else ""
                                    
                                    if sl_hit:
                                        await log_callback(f"🚨 MAX PAIN / GAP SL HIT {lbl}! Closed {close_qty}x {opt_symbol} for {strat_name}.", target_user=user, type_icon="🛑", color="#ff0000")
                                        trade["qty"] = 0
                                    elif tp1_hit:
                                        pct_txt = "100%" if close_qty == qty else "50%"
                                        await log_callback(f"🎯 T1 (1:1 Gap) HIT {lbl}! Booked {pct_txt} ({close_qty}x). SL Trailed!", target_user=user, type_icon="💰", color="#10b981")
                                        trade["sl_spot"] = trade["entry_spot"] 
                                        trade["stage"] = 1 
                                        trade["qty"] -= close_qty 
                                        async with mem.lock:
                                            if opt_symbol in mem.active_trades and user in mem.active_trades[opt_symbol]:
                                                mem.active_trades[opt_symbol][user][0]["sl"] = trade["sl_spot"]
                                    elif tp2_hit:
                                        await log_callback(f"🏆 T2 (1:2 Gap) HIT {lbl}! Fully Closed.", target_user=user, type_icon="🏆", color="#10b981")
                                        trade["qty"] = 0

                                    async with mem.lock:
                                        u_db_obj = mem.users_db.get(user, {})
                                        updates = {}
                                        if is_paper: updates['paper_realized_pnl'] = u_db_obj.get('paper_realized_pnl', 0.0) + pnl
                                        else: updates['total_realized_pnl'] = u_db.get('total_realized_pnl', 0.0) + pnl
                                        await asyncio.to_thread(update_user_db_safe, user, updates)
                                        await asyncio.to_thread(save_option_history_sync, user, opt_symbol, strat_name, trade_dir, entry_price, curr_opt_price, pnl, is_paper, close_qty)
                                        
                                    if trade["qty"] <= 0:
                                        ACTIVE_OPTION_TRADES[coin][user].remove(trade)
                                        async with mem.lock:
                                            if opt_symbol in mem.active_trades and user in mem.active_trades[opt_symbol]:
                                                mem.active_trades[opt_symbol][user] = []

                    # We read the first expiry for global logs only
                    global_active_expiry = coin_data["expiries"][0]
                    global_reversals_data = coin_data.get("reversals_data", {}).get(global_active_expiry)
                    
                    if global_reversals_data:
                        d_calls = global_reversals_data.get("D_Calls", [])
                        d_puts = global_reversals_data.get("D_Puts", [])

                        d1_c = d_calls[0] if len(d_calls) > 0 else 999999
                        d2_c = d_calls[1] if len(d_calls) > 1 else 999999
                        d3_c = d_calls[2] if len(d_calls) > 2 else 999999

                        d1_p = d_puts[0] if len(d_puts) > 0 else 0
                        d2_p = d_puts[1] if len(d_puts) > 1 else 0
                        d3_p = d_puts[2] if len(d_puts) > 2 else 0
                        
                        if live_price >= d1_c and LAST_D1_SIDE.get(coin) != "CALL":
                            LAST_D1_SIDE[coin] = "CALL"
                            global_key = f"{coin}_GLOBAL_D1_CALL"
                            if current_time - last_trigger_times.get(global_key, 0) > 300:
                                await log_callback(f"Global Signal Detected: [D1 CALL] Line Triggered @ ${live_price:,.2f} on {sym}", target_user="ALL", type_icon="🔔", color="#3b82f6")
                                last_trigger_times[global_key] = current_time

                        if live_price <= d1_p and d1_p > 0 and LAST_D1_SIDE.get(coin) != "PUT":
                            LAST_D1_SIDE[coin] = "PUT"
                            global_key = f"{coin}_GLOBAL_D1_PUT"
                            if current_time - last_trigger_times.get(global_key, 0) > 300:
                                await log_callback(f"Global Signal Detected: [D1 PUT] Line Triggered @ ${live_price:,.2f} on {sym}", target_user="ALL", type_icon="🔔", color="#3b82f6")
                                last_trigger_times[global_key] = current_time

                    for user, u_db in users_db.items():
                        if not u_db.get("active", True) or not u_db.get("is_running", False):
                            if user in PYRAMID_STATE.get(coin, {}): del PYRAMID_STATE[coin][user]
                            if user in ACTIVE_OPTION_TRADES.get(coin, {}): ACTIVE_OPTION_TRADES[coin][user] = []
                            async with mem.lock:
                                for active_sym_dict in mem.active_trades.values():
                                    if user in active_sym_dict: active_sym_dict[user] = []
                            continue

                        if not u_db.get("symbol_switches", {}).get(sym, True): continue

                        # 🔥 USER EXPIRY SELECTION LOGIC 🔥
                        user_chosen_expiry = u_db.get("selected_expiry", {}).get(coin)
                        if user_chosen_expiry and user_chosen_expiry in coin_data["expiries"]:
                            active_expiry = user_chosen_expiry
                        else:
                            active_expiry = coin_data["expiries"][0]

                        reversals_data = coin_data.get("reversals_data", {}).get(active_expiry)
                        chain_list = coin_data.get("chain_data", {}).get(active_expiry, [])
                        if not reversals_data: continue

                        current_scenario = int(reversals_data.get("Scenario", 1))

                        ce_symbol = None
                        for item in reversed(chain_list):
                            if item.get("ce_delta", 0) >= 0.59 and item.get("ce_symbol"):
                                ce_symbol = item["ce_symbol"]
                                break

                        pe_symbol = None
                        for item in chain_list:
                            if abs(item.get("pe_delta", 0)) >= 0.59 and item.get("pe_symbol"):
                                pe_symbol = item["pe_symbol"]
                                break

                        strike_gap_val = 200 if coin == "BTC" else 10
                        atm_strike_val = int(round(live_price / strike_gap_val) * strike_gap_val)
                        
                        ce_sell_strike = atm_strike_val 
                        pe_sell_strike = atm_strike_val 
                        
                        ce_symbol_sell = f"C-{coin}-{ce_sell_strike}-{active_expiry}"
                        pe_symbol_sell = f"P-{coin}-{pe_sell_strike}-{active_expiry}"

                        d_calls = reversals_data.get("D_Calls", [])
                        d_puts = reversals_data.get("D_Puts", [])
                        d1_c = d_calls[0] if len(d_calls) > 0 else 999999
                        d2_c = d_calls[1] if len(d_calls) > 1 else 999999
                        d3_c = d_calls[2] if len(d_calls) > 2 else 999999
                        d1_p = d_puts[0] if len(d_puts) > 0 else 0
                        d2_p = d_puts[1] if len(d_puts) > 1 else 0
                        d3_p = d_puts[2] if len(d_puts) > 2 else 0
                        d_cushion = 5.0 if coin == "BTC" else (2.0 if coin == "XAUT" else 1.0)
                        
                        is_paper = u_db.get("is_paper_trading", False)
                        dec_k, dec_s = decode_key(u_db.get('api_key')), decode_key(u_db.get('api_secret'))
                        if not is_paper and (not dec_k or not dec_s): continue 
                        
                        user_active_trades = ACTIVE_OPTION_TRADES.get(coin, {}).get(user, [])
                        
                        user_coin_busy = False
                        if len(user_active_trades) > 0:
                            user_coin_busy = True
                        for s_key in ["OPTION SELLING CE", "OPTION SELLING PE", "TEST D1 CALL", "TEST D1 PUT"]:
                            if PYRAMID_STATE.get(coin, {}).get(user, {}).get(s_key, {}).get("stage", 0) > 0:
                                user_coin_busy = True
                                break

                        if coin == "BTC":
                            def_base_qty = int(u_db.get("btc_opt_base_qty", 1))
                            def_avg_qty = int(u_db.get("btc_opt_avg_qty", 2))
                        elif coin == "ETH":
                            def_base_qty = int(u_db.get("eth_opt_base_qty", 1))
                            def_avg_qty = int(u_db.get("eth_opt_avg_qty", 2))
                        else:
                            def_base_qty = int(u_db.get("xaut_opt_base_qty", 1))
                            def_avg_qty = int(u_db.get("xaut_opt_avg_qty", 2))

                        risk_mode = u_db.get("risk_mode", False)
                        risk_value_usd = float(u_db.get("risk_value", 1000.0)) / 84.0

                        # 🔥 THE 33% / 67% AUTO-RISK SPLIT LOGIC 🔥
                        def get_dynamic_qty(price, is_sell=False, is_avg=False):
                            if not risk_mode or price <= 0:
                                return def_avg_qty if is_avg else def_base_qty
                                
                            risk_per_qty = (price * 0.50) if is_sell else (price * 0.30)
                            if risk_per_qty <= 0: return def_avg_qty if is_avg else def_base_qty
                            
                            # 33% Budget Base (D1) ke liye, 67% Budget Averaging (D2) ke liye
                            if is_avg:
                                allocated_risk = risk_value_usd * 0.67
                            else:
                                allocated_risk = risk_value_usd * 0.33
                                
                            calc_q = int(allocated_risk / risk_per_qty)
                            return max(1, calc_q) # Kam se kam 1 lot hamesha uthayega

                        if user not in PYRAMID_STATE[coin]: 
                            PYRAMID_STATE[coin][user] = {
                                "OPTION SELLING CE": {"stage": 0, "symbol": ce_symbol_sell, "total_qty": 0, "initial_qty": 0, "avg_entry_premium": 0.0, "first_entry_premium": 0.0, "sl_premium": 0.0, "locked_levels": {}},
                                "OPTION SELLING PE": {"stage": 0, "symbol": pe_symbol_sell, "total_qty": 0, "initial_qty": 0, "avg_entry_premium": 0.0, "first_entry_premium": 0.0, "sl_premium": 0.0, "locked_levels": {}},
                                "TEST D1 CALL": {"stage": 0, "symbol": pe_symbol, "total_qty": 0, "initial_qty": 0, "avg_entry_premium": 0.0, "first_entry_premium": 0.0, "sl_premium": 0.0, "locked_levels": {}}, 
                                "TEST D1 PUT": {"stage": 0, "symbol": ce_symbol, "total_qty": 0, "initial_qty": 0, "avg_entry_premium": 0.0, "first_entry_premium": 0.0, "sl_premium": 0.0, "locked_levels": {}}
                            }
                        
                        for s_key in ["OPTION SELLING CE", "OPTION SELLING PE", "TEST D1 CALL", "TEST D1 PUT"]:
                            if "first_entry_premium" not in PYRAMID_STATE[coin][user][s_key]:
                                PYRAMID_STATE[coin][user][s_key]["first_entry_premium"] = 0.0
                                PYRAMID_STATE[coin][user][s_key]["sl_premium"] = 0.0
                                PYRAMID_STATE[coin][user][s_key]["avg_entry_premium"] = 0.0
                                PYRAMID_STATE[coin][user][s_key]["initial_qty"] = PYRAMID_STATE[coin][user][s_key].get("total_qty", 0)
                            if "gap" not in PYRAMID_STATE[coin][user][s_key]:
                                PYRAMID_STATE[coin][user][s_key]["gap"] = 0.0
                            if "locked_levels" not in PYRAMID_STATE[coin][user][s_key]:
                                PYRAMID_STATE[coin][user][s_key]["locked_levels"] = {}

                        # =========================================================================
                        # 🔥 TREND FILTER VARIABLES 🔥
                        # =========================================================================
                        is_bullish_market = current_scenario in [3, 5, 7] # Slight Bullish or Bull Run
                        is_bearish_market = current_scenario in [2, 4, 6] # Slight Bearish or Blood Bath

                        # =========================================================================
                        # 🔥 1. OPTION SELLING CE (D1 Call Trigger -> SELL CE)
                        # =========================================================================
                        if u_db.get("strategy_switches", {}).get("OPTION SELLING CE", False):
                            state = PYRAMID_STATE[coin][user]["OPTION SELLING CE"]
                            
                            curr_opt_price = 0.0
                            for item in chain_list:
                                if item.get("ce_symbol") == state["symbol"]:
                                    curr_opt_price = float(item.get("ce_ltp", 0))
                                    break

                            l_d1_c = state.get("locked_levels", {}).get("d1_c", d1_c)
                            l_d2_c = state.get("locked_levels", {}).get("d2_c", d2_c)
                            l_d3_c = state.get("locked_levels", {}).get("d3_c", d3_c)
                            l_d1_p = state.get("locked_levels", {}).get("d1_p", d1_p)
                            l_d2_p = state.get("locked_levels", {}).get("d2_p", d2_p)
                            l_d3_p = state.get("locked_levels", {}).get("d3_p", d3_p)

                            is_sl_hit = False
                            sl_reason = ""
                            entry_used = state["avg_entry_premium"] if state["avg_entry_premium"] > 0 else state["first_entry_premium"]
                            gap = state.get("gap", 0.0)
                            
                            if state["stage"] in [1, 2] and live_price >= l_d3_c and l_d3_c > 0:
                                is_sl_hit = True
                                sl_reason = f"D3 Call Hard SL Hit (@ Spot ${live_price:,.2f})"
                            elif state["stage"] in [1, 2] and gap > 0 and curr_opt_price >= (entry_used + gap):
                                is_sl_hit = True
                                sl_reason = f"Premium Hard SL Hit (Gap Risk > {gap:.2f})"
                            elif state["stage"] >= 10 and curr_opt_price >= state["sl_premium"] and curr_opt_price > 0:
                                is_sl_hit = True
                                sl_reason = f"Trailing SL Hit (Cost @ ${state['sl_premium']:.2f})"

                            if is_sl_hit:
                                success = False
                                if is_paper: success = True
                                else:
                                    res = await async_place_option_entry(session, user, state["symbol"], state["total_qty"], "buy", dec_k, dec_s)
                                    if res and res.get("success"): success = True

                                if success:
                                    pnl = round((entry_used - curr_opt_price) * state["total_qty"], 2)
                                    async with mem.lock:
                                        db_updates = {}
                                        if is_paper: db_updates['paper_realized_pnl'] = u_db.get('paper_realized_pnl', 0.0) + pnl
                                        else: db_updates['total_realized_pnl'] = u_db.get('total_realized_pnl', 0.0) + pnl
                                        await asyncio.to_thread(update_user_db_safe, user, db_updates)
                                        await asyncio.to_thread(save_option_history_sync, user, state["symbol"], "OPT SELL CE", "sell", entry_used, curr_opt_price, pnl, is_paper, state["total_qty"])
                                        if state["symbol"] in mem.active_trades and user in mem.active_trades[state["symbol"]]: mem.active_trades[state["symbol"]][user] = []
                                    lbl = "(PAPER)" if is_paper else ""
                                    icon_color = "#ef4444" if "Hard SL" in sl_reason else "#38bdf8"
                                    await log_callback(f"🛑 [OPT SELL CE {lbl}] {sl_reason}! Bought back {state['total_qty']} lots. PnL: ${pnl}", target_user=user, type_icon="🛑", color=icon_color)
                                    state["stage"], state["total_qty"], state["initial_qty"], state["avg_entry_premium"], state["first_entry_premium"] = 0, 0, 0, 0.0, 0.0
                                    state["locked_levels"] = {}
                                    continue

                            if state["stage"] in [1, 2]:
                                t1_hit = False
                                t1_name = ""
                                if state["stage"] == 2 and live_price <= (l_d1_c + d_cushion):
                                    t1_hit = True
                                    sl_to_set = state["avg_entry_premium"]
                                    t1_name = "D1 Call (1st Entry Returned)"
                                elif state["stage"] == 1 and live_price <= (l_d1_p + d_cushion) and l_d1_p > 0:
                                    t1_hit = True
                                    sl_to_set = state["first_entry_premium"]
                                    t1_name = "D1 Put"

                                if gap > 0 and curr_opt_price <= (entry_used - (gap * 1.00)):
                                    t1_hit = True
                                    sl_to_set = entry_used 
                                    t1_name = "Premium T1 (1:1 Gap)"

                                if t1_hit:
                                    close_qty = state["total_qty"] if state["total_qty"] == 1 else int(state["total_qty"] * 0.50)
                                    success = False
                                    if is_paper: success = True
                                    else:
                                        res = await async_place_option_entry(session, user, state["symbol"], close_qty, "buy", dec_k, dec_s)
                                        if res and res.get("success"): success = True

                                    if success:
                                        state["total_qty"] -= close_qty
                                        state["sl_premium"] = sl_to_set 
                                        state["stage"] = 10 
                                        
                                        pnl = round((entry_used - curr_opt_price) * close_qty, 2)
                                        async with mem.lock:
                                            db_updates = {}
                                            if is_paper: db_updates['paper_realized_pnl'] = u_db.get('paper_realized_pnl', 0.0) + pnl
                                            else: db_updates['total_realized_pnl'] = u_db.get('total_realized_pnl', 0.0) + pnl
                                            await asyncio.to_thread(update_user_db_safe, user, db_updates)
                                            await asyncio.to_thread(save_option_history_sync, user, state["symbol"], "OPT SELL CE", "sell", entry_used, curr_opt_price, pnl, is_paper, close_qty)
                                            if state["symbol"] in mem.active_trades and user in mem.active_trades[state["symbol"]]: 
                                                mem.active_trades[state["symbol"]][user][0]["qty"] = state["total_qty"]
                                                mem.active_trades[state["symbol"]][user][0]["sl"] = state["sl_premium"] 
                                        lbl = "(PAPER)" if is_paper else ""
                                        pct_text = "100%" if state["total_qty"] == 0 else "50%"
                                        await log_callback(f"🎯 [OPT SELL CE {lbl}] Target 1 ({t1_name}) Hit! Booked {pct_text} ({close_qty}x). SL Trailed to Cost (${state['sl_premium']:.2f}).", target_user=user, type_icon="💰", color="#10b981")
                                        if state["total_qty"] <= 0: 
                                            state["stage"], state["avg_entry_premium"], state["first_entry_premium"] = 0, 0.0, 0.0
                                            state["locked_levels"] = {}

                            elif state["stage"] == 10:
                                t2_hit = False
                                t2_name = ""
                                if live_price <= l_d2_p and l_d2_p > 0:
                                    t2_hit = True
                                    t2_name = "D2 Put"
                                if gap > 0 and curr_opt_price <= (entry_used - (gap * 2.00)):
                                    t2_hit = True
                                    t2_name = "Premium T2 (1:2 Gap)"

                                if t2_hit:
                                    close_qty = max(1, int(state["initial_qty"] * 0.25))
                                    close_qty = min(close_qty, state["total_qty"])
                                    success = False
                                    if is_paper: success = True
                                    else:
                                        res = await async_place_option_entry(session, user, state["symbol"], close_qty, "buy", dec_k, dec_s)
                                        if res and res.get("success"): success = True

                                    if success:
                                        state["total_qty"] -= close_qty
                                        state["stage"] = 11
                                        pnl = round((entry_used - curr_opt_price) * close_qty, 2)
                                        state["sl_premium"] = entry_used - (gap * 1.00) if gap > 0 else state["first_entry_premium"]
                                        async with mem.lock:
                                            db_updates = {}
                                            if is_paper: db_updates['paper_realized_pnl'] = u_db.get('paper_realized_pnl', 0.0) + pnl
                                            else: db_updates['total_realized_pnl'] = u_db.get('total_realized_pnl', 0.0) + pnl
                                            await asyncio.to_thread(update_user_db_safe, user, db_updates)
                                            await asyncio.to_thread(save_option_history_sync, user, state["symbol"], "OPT SELL CE", "sell", entry_used, curr_opt_price, pnl, is_paper, close_qty)
                                            if state["symbol"] in mem.active_trades and user in mem.active_trades[state["symbol"]]: mem.active_trades[state["symbol"]][user][0]["qty"] = state["total_qty"]
                                        lbl = "(PAPER)" if is_paper else ""
                                        pct_text = "100%" if state["total_qty"] == 0 else "25%"
                                        await log_callback(f"🎯 [OPT SELL CE {lbl}] Target 2 ({t2_name}) Hit! Booked {pct_text} ({close_qty}x). SL Trailed @ ${state['sl_premium']:.2f}", target_user=user, type_icon="💰", color="#10b981")
                                        if state["total_qty"] <= 0: 
                                            state["stage"], state["avg_entry_premium"], state["first_entry_premium"] = 0, 0.0, 0.0
                                            state["locked_levels"] = {}

                            elif state["stage"] == 11:
                                t3_hit = False
                                t3_name = ""
                                if live_price >= l_d3_c and l_d3_c > 0:
                                    t3_hit = True
                                    t3_name = "D3 Call"
                                if gap > 0 and curr_opt_price <= (entry_used - (gap * 3.00)):
                                    t3_hit = True
                                    t3_name = "Premium T3 (1:3 Gap)"

                                if t3_hit:
                                    close_qty = state["total_qty"]
                                    success = False
                                    if is_paper: success = True
                                    else:
                                        res = await async_place_option_entry(session, user, state["symbol"], close_qty, "buy", dec_k, dec_s)
                                        if res and res.get("success"): success = True

                                    if success:
                                        pnl = round((entry_used - curr_opt_price) * close_qty, 2)
                                        async with mem.lock:
                                            db_updates = {}
                                            if is_paper: db_updates['paper_realized_pnl'] = u_db.get('paper_realized_pnl', 0.0) + pnl
                                            else: db_updates['total_realized_pnl'] = u_db.get('total_realized_pnl', 0.0) + pnl
                                            await asyncio.to_thread(update_user_db_safe, user, db_updates)
                                            await asyncio.to_thread(save_option_history_sync, user, state["symbol"], "OPT SELL CE", "sell", entry_used, curr_opt_price, pnl, is_paper, close_qty)
                                            if state["symbol"] in mem.active_trades and user in mem.active_trades[state["symbol"]]: mem.active_trades[state["symbol"]][user] = []
                                        lbl = "(PAPER)" if is_paper else ""
                                        await log_callback(f"🏆 [OPT SELL CE {lbl}] Target 3 ({t3_name}) Hit! Fully Closed ({close_qty}x).", target_user=user, type_icon="🏆", color="#10b981")
                                        state["stage"], state["total_qty"], state["initial_qty"], state["avg_entry_premium"], state["first_entry_premium"] = 0, 0, 0, 0.0, 0.0
                                        state["locked_levels"] = {}
                                        continue

                            # 🔥 NAYI ENTRY BLOCK 🔥
                            if state["stage"] == 0 and ce_symbol_sell and not user_coin_busy:
                                opt_price = 0.0
                                for item in chain_list:
                                    if item.get("ce_symbol") == ce_symbol_sell:
                                        opt_price = float(item.get("ce_ltp", 0))
                                        break

                                if LAST_D1_SIDE.get(coin) == "CALL" and live_price >= (d1_c - d_cushion) and d1_c > 0:
                                    trigger_key = f"{coin}_D1_CALL_OPT_SELL_ENTRY_{user}"
                                    if current_time - last_trigger_times.get(trigger_key, 0) > 300:
                                        if is_bullish_market:
                                            last_trigger_times[trigger_key] = current_time
                                            lbl = "(PAPER)" if is_paper else ""
                                            await log_callback(f"🛡️ Smart Block: Skipped {coin} D1 Call Sell {lbl}! (Market is Bullish)", target_user=user, type_icon="🛡️", color="#f59e0b")
                                        else:
                                            base_qty = get_dynamic_qty(opt_price, is_sell=True, is_avg=False)
                                            success = False
                                            if is_paper: success = True
                                            else:
                                                res = await async_place_option_entry(session, user, ce_symbol_sell, base_qty, "sell", dec_k, dec_s)
                                                if isinstance(res, dict) and res.get("success"): 
                                                    success = True
                                                else:
                                                    err_msg = str(res.get('error', res)) if isinstance(res, dict) else str(res)
                                                    await log_callback(f"❌ [OPT SELL CE] Order Failed: {err_msg}", target_user=user, type_icon="❌", color="#ef4444")

                                            if success:
                                                state["stage"] = 1
                                                state["total_qty"] = base_qty
                                                state["initial_qty"] = base_qty
                                                state["first_entry_premium"] = opt_price
                                                state["symbol"] = ce_symbol_sell 
                                                state["locked_levels"] = {"d1_c": d1_c, "d2_c": d2_c, "d3_c": d3_c, "d1_p": d1_p, "d2_p": d2_p, "d3_p": d3_p}
                                                
                                                ce_delta = 0.50
                                                for item in chain_list:
                                                    if item.get("ce_symbol") == ce_symbol_sell:
                                                        ce_delta = abs(float(item.get("ce_delta", 0.50)))
                                                        break
                                                spot_risk = abs(d3_c - live_price) if d3_c > 0 and d3_c != 999999 else 0
                                                state["gap"] = spot_risk * ce_delta if spot_risk > 0 else (opt_price * 0.35)

                                                last_trigger_times[trigger_key] = current_time
                                                user_coin_busy = True 

                                                lbl = "(PAPER)" if is_paper else ""
                                                await log_callback(f"🎯 [OPT SELL CE {lbl}] D1 Call Touched! SOLD {base_qty}x Lot [ATM Strike] {ce_symbol_sell} @ ${opt_price:.2f}. Gap Risk: ${state['gap']:.2f} 🔒", target_user=user, type_icon="📉", color="#f59e0b")
                                                async with mem.lock:
                                                    if state["symbol"] not in mem.active_trades: mem.active_trades[state["symbol"]] = {}
                                                    mem.active_trades[state["symbol"]][user] = [{"is_triggered": True, "entry_price": opt_price, "qty": base_qty, "strategy": "OPT SELL CE", "sl": d3_c, "targets": {1: d1_p}, "current_stage": 0, "side": "sell"}]

                            elif state["stage"] == 1:
                                if live_price >= (l_d2_c - d_cushion) and l_d2_c > 0:
                                    trigger_key = f"{coin}_D2_CALL_OPT_SELL_AVG_{user}"
                                    if current_time - last_trigger_times.get(trigger_key, 0) > 300:
                                        qty_to_add = get_dynamic_qty(curr_opt_price, is_sell=True, is_avg=True)
                                        success = False
                                        if is_paper: success = True
                                        else:
                                            res = await async_place_option_entry(session, user, state["symbol"], qty_to_add, "sell", dec_k, dec_s)
                                            if isinstance(res, dict) and res.get("success"): 
                                                success = True
                                            else:
                                                err_msg = str(res.get('error', res)) if isinstance(res, dict) else str(res)
                                                await log_callback(f"❌ [OPT SELL CE] Averaging Failed: {err_msg}", target_user=user, type_icon="❌", color="#ef4444")

                                        if success:
                                            old_val = state["total_qty"] * state["first_entry_premium"]
                                            new_val = qty_to_add * curr_opt_price
                                            state["total_qty"] += qty_to_add
                                            state["initial_qty"] = state["total_qty"]
                                            state["avg_entry_premium"] = round((old_val + new_val) / state["total_qty"], 2)
                                            state["stage"] = 2

                                            last_trigger_times[trigger_key] = current_time
                                            lbl = "(PAPER)" if is_paper else ""
                                            await log_callback(f"🔥 [OPT SELL CE {lbl}] D2 Call Averaging! Added {qty_to_add}x Lots. New Avg Premium: ${state['avg_entry_premium']:.2f}", target_user=user, type_icon="🔥", color="#10b981")
                                            async with mem.lock:
                                                if state["symbol"] not in mem.active_trades: mem.active_trades[state["symbol"]] = {}
                                                if user in mem.active_trades[state["symbol"]]:
                                                    mem.active_trades[state["symbol"]][user][0]["qty"] = state["total_qty"]
                                                    mem.active_trades[state["symbol"]][user][0]["entry_price"] = state["avg_entry_premium"]

                        # =========================================================================
                        # 🔥 2. OPTION SELLING PE (D1 Put Trigger -> SELL PE) 
                        # =========================================================================
                        if u_db.get("strategy_switches", {}).get("OPTION SELLING PE", False):
                            state = PYRAMID_STATE[coin][user]["OPTION SELLING PE"]
                            
                            curr_opt_price = 0.0
                            for item in chain_list:
                                if item.get("pe_symbol") == state["symbol"]:
                                    curr_opt_price = float(item.get("pe_ltp", 0))
                                    break

                            l_d1_c = state.get("locked_levels", {}).get("d1_c", d1_c)
                            l_d2_c = state.get("locked_levels", {}).get("d2_c", d2_c)
                            l_d3_c = state.get("locked_levels", {}).get("d3_c", d3_c)
                            l_d1_p = state.get("locked_levels", {}).get("d1_p", d1_p)
                            l_d2_p = state.get("locked_levels", {}).get("d2_p", d2_p)
                            l_d3_p = state.get("locked_levels", {}).get("d3_p", d3_p)

                            is_sl_hit = False
                            sl_reason = ""
                            entry_used = state["avg_entry_premium"] if state["avg_entry_premium"] > 0 else state["first_entry_premium"]
                            gap = state.get("gap", 0.0)

                            if state["stage"] in [1, 2] and live_price <= l_d3_p and l_d3_p > 0:
                                is_sl_hit = True
                                sl_reason = f"D3 Put Hard SL Hit (@ Spot ${live_price:,.2f})"
                            elif state["stage"] in [1, 2] and gap > 0 and curr_opt_price >= (entry_used + gap):
                                is_sl_hit = True
                                sl_reason = f"Premium Hard SL Hit (Gap Risk > {gap:.2f})"
                            elif state["stage"] >= 10 and curr_opt_price >= state["sl_premium"] and curr_opt_price > 0:
                                is_sl_hit = True
                                sl_reason = f"Trailing SL Hit (Cost @ ${state['sl_premium']:.2f})"

                            if is_sl_hit:
                                success = False
                                if is_paper: success = True
                                else:
                                    res = await async_place_option_entry(session, user, state["symbol"], state["total_qty"], "buy", dec_k, dec_s)
                                    if res and res.get("success"): success = True

                                if success:
                                    pnl = round((entry_used - curr_opt_price) * state["total_qty"], 2)
                                    async with mem.lock:
                                        db_updates = {}
                                        if is_paper: db_updates['paper_realized_pnl'] = u_db.get('paper_realized_pnl', 0.0) + pnl
                                        else: db_updates['total_realized_pnl'] = u_db.get('total_realized_pnl', 0.0) + pnl
                                        await asyncio.to_thread(update_user_db_safe, user, db_updates)
                                        await asyncio.to_thread(save_option_history_sync, user, state["symbol"], "OPT SELL PE", "sell", entry_used, curr_opt_price, pnl, is_paper, state["total_qty"])
                                        if state["symbol"] in mem.active_trades and user in mem.active_trades[state["symbol"]]: mem.active_trades[state["symbol"]][user] = []
                                    lbl = "(PAPER)" if is_paper else ""
                                    icon_color = "#ef4444" if "Hard SL" in sl_reason else "#38bdf8"
                                    await log_callback(f"🛑 [OPT SELL PE {lbl}] {sl_reason}! Bought back {state['total_qty']} lots. PnL: ${pnl}", target_user=user, type_icon="🛑", color=icon_color)
                                    state["stage"], state["total_qty"], state["initial_qty"], state["avg_entry_premium"], state["first_entry_premium"] = 0, 0, 0, 0.0, 0.0
                                    state["locked_levels"] = {}
                                    continue

                            if state["stage"] in [1, 2]:
                                t1_hit = False
                                t1_name = ""
                                if state["stage"] == 2 and live_price >= (l_d1_p - d_cushion):
                                    t1_hit = True
                                    sl_to_set = state["avg_entry_premium"]
                                    t1_name = "D1 Put (1st Entry Returned)"
                                elif state["stage"] == 1 and live_price >= (l_d1_c - d_cushion) and l_d1_c > 0:
                                    t1_hit = True
                                    sl_to_set = state["first_entry_premium"]
                                    t1_name = "D1 Call"

                                if gap > 0 and curr_opt_price <= (entry_used - (gap * 1.00)):
                                    t1_hit = True
                                    sl_to_set = entry_used 
                                    t1_name = "Premium T1 (1:1 Gap)"

                                if t1_hit:
                                    close_qty = state["total_qty"] if state["total_qty"] == 1 else int(state["total_qty"] * 0.50)
                                    success = False
                                    if is_paper: success = True
                                    else:
                                        res = await async_place_option_entry(session, user, state["symbol"], close_qty, "buy", dec_k, dec_s)
                                        if res and res.get("success"): success = True

                                    if success:
                                        state["total_qty"] -= close_qty
                                        state["sl_premium"] = sl_to_set
                                        state["stage"] = 10
                                        pnl = round((entry_used - curr_opt_price) * close_qty, 2)
                                        async with mem.lock:
                                            db_updates = {}
                                            if is_paper: db_updates['paper_realized_pnl'] = u_db.get('paper_realized_pnl', 0.0) + pnl
                                            else: db_updates['total_realized_pnl'] = u_db.get('total_realized_pnl', 0.0) + pnl
                                            await asyncio.to_thread(update_user_db_safe, user, db_updates)
                                            await asyncio.to_thread(save_option_history_sync, user, state["symbol"], "OPT SELL PE", "sell", entry_used, curr_opt_price, pnl, is_paper, close_qty)
                                            if state["symbol"] in mem.active_trades and user in mem.active_trades[state["symbol"]]: 
                                                mem.active_trades[state["symbol"]][user][0]["qty"] = state["total_qty"]
                                                mem.active_trades[state["symbol"]][user][0]["sl"] = state["sl_premium"]
                                        lbl = "(PAPER)" if is_paper else ""
                                        pct_text = "100%" if state["total_qty"] == 0 else "50%"
                                        await log_callback(f"🎯 [OPT SELL PE {lbl}] Target 1 ({t1_name}) Hit! Booked {pct_text} ({close_qty}x). SL Trailed to Cost (${state['sl_premium']:.2f}).", target_user=user, type_icon="💰", color="#10b981")
                                        if state["total_qty"] <= 0: 
                                            state["stage"], state["avg_entry_premium"], state["first_entry_premium"] = 0, 0.0, 0.0
                                            state["locked_levels"] = {}

                            elif state["stage"] == 10:
                                t2_hit = False
                                t2_name = ""
                                if live_price >= l_d2_c and l_d2_c > 0:
                                    t2_hit = True
                                    t2_name = "D2 Call"
                                if gap > 0 and curr_opt_price <= (entry_used - (gap * 2.00)):
                                    t2_hit = True
                                    t2_name = "Premium T2 (1:2 Gap)"

                                if t2_hit:
                                    close_qty = max(1, int(state["initial_qty"] * 0.25))
                                    close_qty = min(close_qty, state["total_qty"])
                                    success = False
                                    if is_paper: success = True
                                    else:
                                        res = await async_place_option_entry(session, user, state["symbol"], close_qty, "buy", dec_k, dec_s)
                                        if res and res.get("success"): success = True

                                    if success:
                                        state["total_qty"] -= close_qty
                                        state["stage"] = 11
                                        pnl = round((entry_used - curr_opt_price) * close_qty, 2)
                                        state["sl_premium"] = entry_used - (gap * 1.00) if gap > 0 else state["first_entry_premium"]
                                        async with mem.lock:
                                            db_updates = {}
                                            if is_paper: db_updates['paper_realized_pnl'] = u_db.get('paper_realized_pnl', 0.0) + pnl
                                            else: db_updates['total_realized_pnl'] = u_db.get('total_realized_pnl', 0.0) + pnl
                                            await asyncio.to_thread(update_user_db_safe, user, db_updates)
                                            await asyncio.to_thread(save_option_history_sync, user, state["symbol"], "OPT SELL PE", "sell", entry_used, curr_opt_price, pnl, is_paper, close_qty)
                                            if state["symbol"] in mem.active_trades and user in mem.active_trades[state["symbol"]]: mem.active_trades[state["symbol"]][user][0]["qty"] = state["total_qty"]
                                        lbl = "(PAPER)" if is_paper else ""
                                        pct_text = "100%" if state["total_qty"] == 0 else "25%"
                                        await log_callback(f"🎯 [OPT SELL PE {lbl}] Target 2 ({t2_name}) Hit! Booked {pct_text} ({close_qty}x). SL Trailed @ ${state['sl_premium']:.2f}", target_user=user, type_icon="💰", color="#10b981")
                                        if state["total_qty"] <= 0: 
                                            state["stage"], state["avg_entry_premium"], state["first_entry_premium"] = 0, 0.0, 0.0
                                            state["locked_levels"] = {}

                            elif state["stage"] == 11:
                                t3_hit = False
                                t3_name = ""
                                if live_price >= l_d3_c and l_d3_c > 0: 
                                    t3_hit = True
                                    t3_name = "D3 Call"
                                if gap > 0 and curr_opt_price <= (entry_used - (gap * 3.00)):
                                    t3_hit = True
                                    t3_name = "Premium T3 (1:3 Gap)"

                                if t3_hit:
                                    close_qty = state["total_qty"]
                                    success = False
                                    if is_paper: success = True
                                    else:
                                        res = await async_place_option_entry(session, user, state["symbol"], close_qty, "buy", dec_k, dec_s)
                                        if res and res.get("success"): success = True

                                    if success:
                                        pnl = round((entry_used - curr_opt_price) * close_qty, 2)
                                        async with mem.lock:
                                            db_updates = {}
                                            if is_paper: db_updates['paper_realized_pnl'] = u_db.get('paper_realized_pnl', 0.0) + pnl
                                            else: db_updates['total_realized_pnl'] = u_db.get('total_realized_pnl', 0.0) + pnl
                                            await asyncio.to_thread(update_user_db_safe, user, db_updates)
                                            await asyncio.to_thread(save_option_history_sync, user, state["symbol"], "OPT SELL PE", "sell", entry_used, curr_opt_price, pnl, is_paper, close_qty)
                                            if state["symbol"] in mem.active_trades and user in mem.active_trades[state["symbol"]]: mem.active_trades[state["symbol"]][user] = []
                                        lbl = "(PAPER)" if is_paper else ""
                                        await log_callback(f"🏆 [OPT SELL PE {lbl}] Target 3 ({t3_name}) Hit! Fully Closed ({close_qty}x).", target_user=user, type_icon="🏆", color="#10b981")
                                        state["stage"], state["total_qty"], state["initial_qty"], state["avg_entry_premium"], state["first_entry_premium"] = 0, 0, 0, 0.0, 0.0
                                        state["locked_levels"] = {}
                                        continue

                            # 🔥 NAYI ENTRY BLOCK 🔥
                            if state["stage"] == 0 and pe_symbol_sell and not user_coin_busy:
                                opt_price = 0.0
                                for item in chain_list:
                                    if item.get("pe_symbol") == pe_symbol_sell:
                                        opt_price = float(item.get("pe_ltp", 0))
                                        break

                                if LAST_D1_SIDE.get(coin) == "PUT" and live_price <= (d1_p + d_cushion) and d1_p > 0:
                                    trigger_key = f"{coin}_D1_PUT_OPT_SELL_ENTRY_{user}"
                                    if current_time - last_trigger_times.get(trigger_key, 0) > 300:
                                        if is_bearish_market:
                                            last_trigger_times[trigger_key] = current_time
                                            lbl = "(PAPER)" if is_paper else ""
                                            await log_callback(f"🛡️ Smart Block: Skipped {coin} D1 Put Sell {lbl}! (Market is Bearish)", target_user=user, type_icon="🛡️", color="#f59e0b")
                                        else:
                                            base_qty = get_dynamic_qty(opt_price, is_sell=True, is_avg=False)
                                            success = False
                                            if is_paper: success = True
                                            else:
                                                res = await async_place_option_entry(session, user, pe_symbol_sell, base_qty, "sell", dec_k, dec_s)
                                                if isinstance(res, dict) and res.get("success"): 
                                                    success = True
                                                else:
                                                    err_msg = str(res.get('error', res)) if isinstance(res, dict) else str(res)
                                                    await log_callback(f"❌ [OPT SELL PE] Order Failed: {err_msg}", target_user=user, type_icon="❌", color="#ef4444")

                                            if success:
                                                state["stage"] = 1
                                                state["total_qty"] = base_qty
                                                state["initial_qty"] = base_qty
                                                state["first_entry_premium"] = opt_price
                                                state["symbol"] = pe_symbol_sell
                                                state["locked_levels"] = {"d1_c": d1_c, "d2_c": d2_c, "d3_c": d3_c, "d1_p": d1_p, "d2_p": d2_p, "d3_p": d3_p}
                                                
                                                pe_delta = 0.50
                                                for item in chain_list:
                                                    if item.get("pe_symbol") == pe_symbol_sell:
                                                        pe_delta = abs(float(item.get("pe_delta", 0.50)))
                                                        break
                                                spot_risk = abs(live_price - d3_p) if d3_p > 0 else 0
                                                state["gap"] = spot_risk * pe_delta if spot_risk > 0 else (opt_price * 0.35)

                                                last_trigger_times[trigger_key] = current_time
                                                user_coin_busy = True 

                                                lbl = "(PAPER)" if is_paper else ""
                                                await log_callback(f"🎯 [OPT SELL PE {lbl}] D1 Put Touched! SOLD {base_qty}x Lot [ATM Strike] {pe_symbol_sell} @ ${opt_price:.2f}. Gap Risk: ${state['gap']:.2f} 🔒", target_user=user, type_icon="📈", color="#f59e0b")
                                                async with mem.lock:
                                                    if state["symbol"] not in mem.active_trades: mem.active_trades[state["symbol"]] = {}
                                                    mem.active_trades[state["symbol"]][user] = [{"is_triggered": True, "entry_price": opt_price, "qty": base_qty, "strategy": "OPT SELL PE", "sl": d3_p, "targets": {1: d1_c}, "current_stage": 0, "side": "sell"}]

                            elif state["stage"] == 1:
                                if live_price <= (l_d2_p + d_cushion) and l_d2_p > 0:
                                    trigger_key = f"{coin}_D2_PUT_OPT_SELL_AVG_{user}"
                                    if current_time - last_trigger_times.get(trigger_key, 0) > 300:
                                        qty_to_add = get_dynamic_qty(curr_opt_price, is_sell=True, is_avg=True)
                                        success = False
                                        if is_paper: success = True
                                        else:
                                            res = await async_place_option_entry(session, user, state["symbol"], qty_to_add, "sell", dec_k, dec_s)
                                            if isinstance(res, dict) and res.get("success"): 
                                                success = True
                                            else:
                                                err_msg = str(res.get('error', res)) if isinstance(res, dict) else str(res)
                                                await log_callback(f"❌ [OPT SELL PE] Averaging Failed: {err_msg}", target_user=user, type_icon="❌", color="#ef4444")

                                        if success:
                                            old_val = state["total_qty"] * state["first_entry_premium"]
                                            new_val = qty_to_add * curr_opt_price
                                            state["total_qty"] += qty_to_add
                                            state["initial_qty"] = state["total_qty"]
                                            state["avg_entry_premium"] = round((old_val + new_val) / state["total_qty"], 2)
                                            state["stage"] = 2

                                            last_trigger_times[trigger_key] = current_time
                                            lbl = "(PAPER)" if is_paper else ""
                                            await log_callback(f"🔥 [OPT SELL PE {lbl}] D2 Put Averaging! Added {qty_to_add}x Lots. New Avg Premium: ${state['avg_entry_premium']:.2f}", target_user=user, type_icon="🔥", color="#10b981")
                                            async with mem.lock:
                                                if state["symbol"] not in mem.active_trades: mem.active_trades[state["symbol"]] = {}
                                                if user in mem.active_trades[state["symbol"]]:
                                                    mem.active_trades[state["symbol"]][user][0]["qty"] = state["total_qty"]
                                                    mem.active_trades[state["symbol"]][user][0]["entry_price"] = state["avg_entry_premium"]

                        # =========================================================================
                        # 🔥 3. TEST D1 CALL (BUY PE / Bearish Spot)
                        # =========================================================================
                        if u_db.get("strategy_switches", {}).get("TEST D1 CALL", False):
                            state = PYRAMID_STATE[coin][user]["TEST D1 CALL"]
                            
                            curr_opt_price = 0.0
                            for item in chain_list:
                                if item.get("pe_symbol") == state["symbol"]:
                                    curr_opt_price = float(item.get("pe_ltp", 0))
                                    break

                            l_d1_c = state.get("locked_levels", {}).get("d1_c", d1_c)
                            l_d2_c = state.get("locked_levels", {}).get("d2_c", d2_c)
                            l_d3_c = state.get("locked_levels", {}).get("d3_c", d3_c)
                            l_d1_p = state.get("locked_levels", {}).get("d1_p", d1_p)
                            l_d2_p = state.get("locked_levels", {}).get("d2_p", d2_p)
                            l_d3_p = state.get("locked_levels", {}).get("d3_p", d3_p)

                            is_sl_hit = False
                            sl_reason = ""
                            entry_used = state["avg_entry_premium"] if state["avg_entry_premium"] > 0 else state["first_entry_premium"]
                            gap = state.get("gap", 0.0)

                            if state["stage"] in [1, 2] and live_price >= l_d3_c and l_d3_c > 0:
                                is_sl_hit = True
                                sl_reason = f"D3 Hard SL Hit (@ Spot ${live_price:,.2f})"
                            elif state["stage"] in [1, 2] and gap > 0 and curr_opt_price <= (entry_used - gap):
                                is_sl_hit = True
                                sl_reason = f"Premium Hard SL Hit (Gap Risk > {gap:.2f})"
                            elif state["stage"] >= 10 and curr_opt_price <= state["sl_premium"] and curr_opt_price > 0:
                                is_sl_hit = True
                                sl_reason = f"Trailing SL Hit (Cost @ ${state['sl_premium']:.2f})"
                                
                            if is_sl_hit:
                                success = False
                                if is_paper: success = True
                                else:
                                    res = await async_place_option_entry(session, user, state["symbol"], state["total_qty"], "sell", dec_k, dec_s)
                                    if res and res.get("success"): success = True
                                
                                if success:
                                    pnl = round((curr_opt_price - entry_used) * state["total_qty"], 2)
                                    async with mem.lock:
                                        db_updates = {}
                                        if is_paper: db_updates['paper_realized_pnl'] = u_db.get('paper_realized_pnl', 0.0) + pnl
                                        else: db_updates['total_realized_pnl'] = u_db.get('total_realized_pnl', 0.0) + pnl
                                        await asyncio.to_thread(update_user_db_safe, user, db_updates)
                                        await asyncio.to_thread(save_option_history_sync, user, state["symbol"], "TEST D1 CALL", "buy", entry_used, curr_opt_price, pnl, is_paper, state["total_qty"])
                                        if state["symbol"] in mem.active_trades and user in mem.active_trades[state["symbol"]]: mem.active_trades[state["symbol"]][user] = []
                                    lbl = "(PAPER)" if is_paper else ""
                                    icon_color = "#ef4444" if "Hard SL" in sl_reason else "#38bdf8"
                                    await log_callback(f"🛑 [TEST D1 CALL {lbl}] {sl_reason}! Closed {state['total_qty']} lots. PnL: ${pnl}", target_user=user, type_icon="🛑", color=icon_color)
                                    state["stage"], state["total_qty"], state["initial_qty"], state["avg_entry_premium"], state["first_entry_premium"] = 0, 0, 0, 0.0, 0.0
                                    state["locked_levels"] = {}
                                    continue

                            if state["stage"] in [1, 2]:
                                t1_hit = False
                                t1_name = ""
                                if state["stage"] == 2 and live_price <= (l_d1_c + d_cushion):
                                    t1_hit = True
                                    sl_to_set = state["avg_entry_premium"]
                                    t1_name = "D1 Call (1st Entry Returned)"
                                elif state["stage"] == 1 and live_price <= (l_d1_p + d_cushion) and l_d1_p > 0:
                                    t1_hit = True
                                    sl_to_set = state["first_entry_premium"]
                                    t1_name = "D1 Put"

                                if gap > 0 and curr_opt_price >= (entry_used + (gap * 1.00)):
                                    t1_hit = True
                                    sl_to_set = entry_used
                                    t1_name = "Premium T1 (1:1 Gap)"

                                if t1_hit:
                                    close_qty = state["total_qty"] if state["total_qty"] == 1 else int(state["total_qty"] * 0.50)
                                    success = False
                                    if is_paper: success = True
                                    else:
                                        res = await async_place_option_entry(session, user, state["symbol"], close_qty, "sell", dec_k, dec_s)
                                        if res and res.get("success"): success = True
                                        
                                    if success:
                                        state["total_qty"] -= close_qty
                                        state["sl_premium"] = sl_to_set
                                        state["stage"] = 10
                                        pnl = round((curr_opt_price - entry_used) * close_qty, 2)
                                        async with mem.lock:
                                            db_updates = {}
                                            if is_paper: db_updates['paper_realized_pnl'] = u_db.get('paper_realized_pnl', 0.0) + pnl
                                            else: db_updates['total_realized_pnl'] = u_db.get('total_realized_pnl', 0.0) + pnl
                                            await asyncio.to_thread(update_user_db_safe, user, db_updates)
                                            await asyncio.to_thread(save_option_history_sync, user, state["symbol"], "TEST D1 CALL", "buy", entry_used, curr_opt_price, pnl, is_paper, close_qty)
                                            if state["symbol"] in mem.active_trades and user in mem.active_trades[state["symbol"]]: 
                                                mem.active_trades[state["symbol"]][user][0]["qty"] = state["total_qty"]
                                                mem.active_trades[state["symbol"]][user][0]["sl"] = state["sl_premium"]
                                        lbl = "(PAPER)" if is_paper else ""
                                        pct_text = "100%" if state["total_qty"] == 0 else "50%"
                                        await log_callback(f"🎯 [TEST D1 CALL {lbl}] Target 1 ({t1_name}) Hit! Booked {pct_text} ({close_qty}x). SL Trailed to Cost (${state['sl_premium']:.2f}).", target_user=user, type_icon="💰", color="#10b981")
                                        if state["total_qty"] <= 0: 
                                            state["stage"], state["avg_entry_premium"], state["first_entry_premium"] = 0, 0.0, 0.0
                                            state["locked_levels"] = {}
                                
                            elif state["stage"] == 10:
                                t2_hit = False
                                t2_name = ""
                                if live_price <= l_d2_p and l_d2_p > 0:
                                    t2_hit = True
                                    t2_name = "D2 Put"
                                if gap > 0 and curr_opt_price >= (entry_used + (gap * 2.00)):
                                    t2_hit = True
                                    t2_name = "Premium T2 (1:2 Gap)"

                                if t2_hit:
                                    close_qty = max(1, int(state["initial_qty"] * 0.25))
                                    close_qty = min(close_qty, state["total_qty"])
                                    success = False
                                    if is_paper: success = True
                                    else:
                                        res = await async_place_option_entry(session, user, state["symbol"], close_qty, "sell", dec_k, dec_s)
                                        if res and res.get("success"): success = True
                                        
                                    if success:
                                        state["total_qty"] -= close_qty
                                        state["stage"] = 11
                                        pnl = round((curr_opt_price - entry_used) * close_qty, 2)
                                        state["sl_premium"] = entry_used + (gap * 1.00) if gap > 0 else state["first_entry_premium"]
                                        async with mem.lock:
                                            db_updates = {}
                                            if is_paper: db_updates['paper_realized_pnl'] = u_db.get('paper_realized_pnl', 0.0) + pnl
                                            else: db_updates['total_realized_pnl'] = u_db.get('total_realized_pnl', 0.0) + pnl
                                            await asyncio.to_thread(update_user_db_safe, user, db_updates)
                                            await asyncio.to_thread(save_option_history_sync, user, state["symbol"], "TEST D1 CALL", "buy", entry_used, curr_opt_price, pnl, is_paper, close_qty)
                                            if state["symbol"] in mem.active_trades and user in mem.active_trades[state["symbol"]]: mem.active_trades[state["symbol"]][user][0]["qty"] = state["total_qty"]
                                        lbl = "(PAPER)" if is_paper else ""
                                        pct_text = "100%" if state["total_qty"] == 0 else "25%"
                                        await log_callback(f"🎯 [TEST D1 CALL {lbl}] Target 2 ({t2_name}) Hit! Booked {pct_text} ({close_qty}x). SL Trailed @ ${state['sl_premium']:.2f}", target_user=user, type_icon="💰", color="#10b981")
                                        if state["total_qty"] <= 0: 
                                            state["stage"], state["avg_entry_premium"], state["first_entry_premium"] = 0, 0.0, 0.0
                                            state["locked_levels"] = {}

                            elif state["stage"] == 11:
                                t3_hit = False
                                t3_name = ""
                                if live_price <= l_d3_p and l_d3_p > 0: 
                                    t3_hit = True
                                    t3_name = "D3 Put"
                                if gap > 0 and curr_opt_price >= (entry_used + (gap * 3.00)):
                                    t3_hit = True
                                    t3_name = "Premium T3 (1:3 Gap)"

                                if t3_hit:
                                    close_qty = state["total_qty"]
                                    success = False
                                    if is_paper: success = True
                                    else:
                                        res = await async_place_option_entry(session, user, state["symbol"], close_qty, "sell", dec_k, dec_s)
                                        if res and res.get("success"): success = True
                                        
                                    if success:
                                        pnl = round((curr_opt_price - entry_used) * close_qty, 2)
                                        async with mem.lock:
                                            db_updates = {}
                                            if is_paper: db_updates['paper_realized_pnl'] = u_db.get('paper_realized_pnl', 0.0) + pnl
                                            else: db_updates['total_realized_pnl'] = u_db.get('total_realized_pnl', 0.0) + pnl
                                            await asyncio.to_thread(update_user_db_safe, user, db_updates)
                                            await asyncio.to_thread(save_option_history_sync, user, state["symbol"], "TEST D1 CALL", "buy", entry_used, curr_opt_price, pnl, is_paper, close_qty)
                                            if state["symbol"] in mem.active_trades and user in mem.active_trades[state["symbol"]]: mem.active_trades[state["symbol"]][user] = []
                                        lbl = "(PAPER)" if is_paper else ""
                                        await log_callback(f"🏆 [TEST D1 CALL {lbl}] Target 3 ({t3_name}) Hit! Fully Closed ({close_qty}x).", target_user=user, type_icon="🏆", color="#10b981")
                                        state["stage"], state["total_qty"], state["initial_qty"], state["avg_entry_premium"], state["first_entry_premium"] = 0, 0, 0, 0.0, 0.0
                                        state["locked_levels"] = {}
                                        continue

                            if state["stage"] == 0 and pe_symbol and not user_coin_busy:
                                opt_price = 0.0
                                for item in chain_list:
                                    if item.get("pe_symbol") == pe_symbol:
                                        opt_price = float(item.get("pe_ltp", 0))
                                        break

                                if LAST_D1_SIDE.get(coin) == "CALL" and live_price >= (d1_c - d_cushion) and d1_c > 0:
                                    trigger_key = f"{coin}_D1_CALL_TEST_ENTRY_{user}"
                                    if current_time - last_trigger_times.get(trigger_key, 0) > 300:
                                        base_qty = get_dynamic_qty(opt_price, is_sell=False, is_avg=False)
                                        success = False
                                        if is_paper: success = True
                                        else:
                                            res = await async_place_option_entry(session, user, pe_symbol, base_qty, "buy", dec_k, dec_s)
                                            if isinstance(res, dict) and res.get("success"): 
                                                success = True
                                            else:
                                                err_msg = str(res.get('error', res)) if isinstance(res, dict) else str(res)
                                                await log_callback(f"❌ [TEST D1 CALL] Order Failed: {err_msg}", target_user=user, type_icon="❌", color="#ef4444")
                                        
                                        if success:
                                            state["stage"] = 1
                                            state["total_qty"] = base_qty
                                            state["initial_qty"] = base_qty
                                            state["first_entry_premium"] = opt_price
                                            state["symbol"] = pe_symbol
                                            state["locked_levels"] = {"d1_c": d1_c, "d2_c": d2_c, "d3_c": d3_c, "d1_p": d1_p, "d2_p": d2_p, "d3_p": d3_p}
                                            
                                            pe_delta = 0.50
                                            for item in chain_list:
                                                if item.get("pe_symbol") == pe_symbol:
                                                    pe_delta = abs(float(item.get("pe_delta", 0.50)))
                                                    break
                                            spot_risk = abs(d3_c - live_price) if d3_c > 0 and d3_c != 999999 else 0
                                            state["gap"] = spot_risk * pe_delta if spot_risk > 0 else (opt_price * 0.35)

                                            last_trigger_times[trigger_key] = current_time
                                            user_coin_busy = True 
                                            
                                            lbl = "(PAPER)" if is_paper else ""
                                            await log_callback(f"🎯 [TEST D1 CALL {lbl}] D1 Call Touched! Bought {base_qty}x Lot {pe_symbol} @ ${opt_price:.2f}. Gap Risk: ${state['gap']:.2f} 🔒", target_user=user, type_icon="📉", color="#3b82f6")
                                            async with mem.lock:
                                                if state["symbol"] not in mem.active_trades: mem.active_trades[state["symbol"]] = {}
                                                mem.active_trades[state["symbol"]][user] = [{"is_triggered": True, "entry_price": opt_price, "qty": base_qty, "strategy": "D1 CALL", "sl": d3_c, "targets": {1: d1_p}, "current_stage": 0, "side": "buy"}]

                            elif state["stage"] == 1:
                                if live_price >= (l_d2_c - d_cushion) and l_d2_c > 0:
                                    trigger_key = f"{coin}_D2_CALL_TEST_AVG_{user}"
                                    if current_time - last_trigger_times.get(trigger_key, 0) > 300:
                                        qty_to_add = get_dynamic_qty(curr_opt_price, is_sell=False, is_avg=True)
                                        success = False
                                        if is_paper: success = True
                                        else:
                                            res = await async_place_option_entry(session, user, state["symbol"], qty_to_add, "buy", dec_k, dec_s)
                                            if isinstance(res, dict) and res.get("success"): 
                                                success = True
                                            else:
                                                err_msg = str(res.get('error', res)) if isinstance(res, dict) else str(res)
                                                await log_callback(f"❌ [TEST D1 CALL] Averaging Failed: {err_msg}", target_user=user, type_icon="❌", color="#ef4444")
                                            
                                        if success:
                                            old_val = state["total_qty"] * state["first_entry_premium"]
                                            new_val = qty_to_add * curr_opt_price
                                            state["total_qty"] += qty_to_add
                                            state["initial_qty"] = state["total_qty"] 
                                            state["avg_entry_premium"] = round((old_val + new_val) / state["total_qty"], 2)
                                            state["stage"] = 2
                                            
                                            last_trigger_times[trigger_key] = current_time
                                            lbl = "(PAPER)" if is_paper else ""
                                            await log_callback(f"🔥 [TEST D1 CALL {lbl}] D2 Call Averaging! Added {qty_to_add}x Lots. New Avg Premium: ${state['avg_entry_premium']:.2f}", target_user=user, type_icon="🔥", color="#3b82f6")
                                            async with mem.lock:
                                                if state["symbol"] in mem.active_trades and user in mem.active_trades[state["symbol"]]:
                                                    mem.active_trades[state["symbol"]][user][0]["qty"] = state["total_qty"]
                                                    mem.active_trades[state["symbol"]][user][0]["entry_price"] = state["avg_entry_premium"]

                        # =========================================================================
                        # 🔥 4. TEST D1 PUT (BUY CE / Bullish Spot)
                        # =========================================================================
                        if u_db.get("strategy_switches", {}).get("TEST D1 PUT", False):
                            state = PYRAMID_STATE[coin][user]["TEST D1 PUT"]
                            
                            curr_opt_price = 0.0
                            for item in chain_list:
                                if item.get("ce_symbol") == state["symbol"]:
                                    curr_opt_price = float(item.get("ce_ltp", 0))
                                    break

                            l_d1_c = state.get("locked_levels", {}).get("d1_c", d1_c)
                            l_d2_c = state.get("locked_levels", {}).get("d2_c", d2_c)
                            l_d3_c = state.get("locked_levels", {}).get("d3_c", d3_c)
                            l_d1_p = state.get("locked_levels", {}).get("d1_p", d1_p)
                            l_d2_p = state.get("locked_levels", {}).get("d2_p", d2_p)
                            l_d3_p = state.get("locked_levels", {}).get("d3_p", d3_p)

                            is_sl_hit = False
                            sl_reason = ""
                            entry_used = state["avg_entry_premium"] if state["avg_entry_premium"] > 0 else state["first_entry_premium"]
                            gap = state.get("gap", 0.0)

                            if state["stage"] in [1, 2] and live_price <= l_d3_p and l_d3_p > 0: 
                                is_sl_hit = True
                                sl_reason = f"D3 Hard SL Hit (@ Spot ${live_price:,.2f})"
                            elif state["stage"] in [1, 2] and gap > 0 and curr_opt_price <= (entry_used - gap):
                                is_sl_hit = True
                                sl_reason = f"Premium Hard SL Hit (Gap Risk > {gap:.2f})"
                            elif state["stage"] >= 10 and curr_opt_price <= state["sl_premium"] and curr_opt_price > 0:
                                is_sl_hit = True
                                sl_reason = f"Trailing SL Hit (Cost @ ${state['sl_premium']:.2f})"
                                
                            if is_sl_hit:
                                success = False
                                if is_paper: success = True
                                else:
                                    res = await async_place_option_entry(session, user, state["symbol"], state["total_qty"], "sell", dec_k, dec_s)
                                    if res and res.get("success"): success = True
                                
                                if success:
                                    pnl = round((curr_opt_price - entry_used) * state["total_qty"], 2)
                                    async with mem.lock:
                                        db_updates = {}
                                        if is_paper: db_updates['paper_realized_pnl'] = u_db.get('paper_realized_pnl', 0.0) + pnl
                                        else: db_updates['total_realized_pnl'] = u_db.get('total_realized_pnl', 0.0) + pnl
                                        await asyncio.to_thread(update_user_db_safe, user, db_updates)
                                        await asyncio.to_thread(save_option_history_sync, user, state["symbol"], "TEST D1 PUT", "buy", entry_used, curr_opt_price, pnl, is_paper, state["total_qty"])
                                        if state["symbol"] in mem.active_trades and user in mem.active_trades[state["symbol"]]: mem.active_trades[state["symbol"]][user] = []
                                    lbl = "(PAPER)" if is_paper else ""
                                    icon_color = "#ef4444" if "Hard SL" in sl_reason else "#38bdf8"
                                    await log_callback(f"🛑 [TEST D1 PUT {lbl}] {sl_reason}! Closed {state['total_qty']} lots. PnL: ${pnl}", target_user=user, type_icon="🛑", color=icon_color)
                                    state["stage"], state["total_qty"], state["initial_qty"], state["avg_entry_premium"], state["first_entry_premium"] = 0, 0, 0, 0.0, 0.0
                                    state["locked_levels"] = {}
                                    continue

                            if state["stage"] in [1, 2]:
                                t1_hit = False
                                t1_name = ""
                                if state["stage"] == 2 and live_price >= (l_d1_p - d_cushion):
                                    t1_hit = True
                                    sl_to_set = state["avg_entry_premium"]
                                    t1_name = "D1 Put (1st Entry Returned)"
                                elif state["stage"] == 1 and live_price >= (l_d1_c - d_cushion) and l_d1_c > 0:
                                    t1_hit = True
                                    sl_to_set = state["first_entry_premium"]
                                    t1_name = "D1 Call"

                                if gap > 0 and curr_opt_price >= (entry_used + (gap * 1.00)):
                                    t1_hit = True
                                    sl_to_set = entry_used
                                    t1_name = "Premium T1 (1:1 Gap)"

                                if t1_hit:
                                    close_qty = state["total_qty"] if state["total_qty"] == 1 else int(state["total_qty"] * 0.50)
                                    success = False
                                    if is_paper: success = True
                                    else:
                                        res = await async_place_option_entry(session, user, state["symbol"], close_qty, "sell", dec_k, dec_s)
                                        if res and res.get("success"): success = True
                                        
                                    if success:
                                        state["total_qty"] -= close_qty
                                        state["sl_premium"] = sl_to_set
                                        state["stage"] = 10
                                        pnl = round((curr_opt_price - entry_used) * close_qty, 2)
                                        async with mem.lock:
                                            db_updates = {}
                                            if is_paper: db_updates['paper_realized_pnl'] = u_db.get('paper_realized_pnl', 0.0) + pnl
                                            else: db_updates['total_realized_pnl'] = u_db.get('total_realized_pnl', 0.0) + pnl
                                            await asyncio.to_thread(update_user_db_safe, user, db_updates)
                                            await asyncio.to_thread(save_option_history_sync, user, state["symbol"], "TEST D1 PUT", "buy", entry_used, curr_opt_price, pnl, is_paper, close_qty)
                                            if state["symbol"] in mem.active_trades and user in mem.active_trades[state["symbol"]]: 
                                                mem.active_trades[state["symbol"]][user][0]["qty"] = state["total_qty"]
                                                mem.active_trades[state["symbol"]][user][0]["sl"] = state["sl_premium"]
                                        lbl = "(PAPER)" if is_paper else ""
                                        pct_text = "100%" if state["total_qty"] == 0 else "50%"
                                        await log_callback(f"🎯 [TEST D1 PUT {lbl}] Target 1 ({t1_name}) Hit! Booked {pct_text} ({close_qty}x). SL Trailed to Cost (${state['sl_premium']:.2f}).", target_user=user, type_icon="💰", color="#10b981")
                                        if state["total_qty"] <= 0: 
                                            state["stage"], state["avg_entry_premium"], state["first_entry_premium"] = 0, 0.0, 0.0
                                            state["locked_levels"] = {}
                                
                            elif state["stage"] == 10:
                                t2_hit = False
                                t2_name = ""
                                if live_price >= l_d2_c and l_d2_c > 0:
                                    t2_hit = True
                                    t2_name = "D2 Call"
                                if gap > 0 and curr_opt_price >= (entry_used + (gap * 2.00)):
                                    t2_hit = True
                                    t2_name = "Premium T2 (1:2 Gap)"

                                if t2_hit:
                                    close_qty = max(1, int(state["initial_qty"] * 0.25))
                                    close_qty = min(close_qty, state["total_qty"])
                                    success = False
                                    if is_paper: success = True
                                    else:
                                        res = await async_place_option_entry(session, user, state["symbol"], close_qty, "sell", dec_k, dec_s)
                                        if res and res.get("success"): success = True
                                        
                                    if success:
                                        state["total_qty"] -= close_qty
                                        state["stage"] = 11
                                        pnl = round((curr_opt_price - entry_used) * close_qty, 2)
                                        state["sl_premium"] = entry_used + (gap * 1.00) if gap > 0 else state["first_entry_premium"]
                                        async with mem.lock:
                                            db_updates = {}
                                            if is_paper: db_updates['paper_realized_pnl'] = u_db.get('paper_realized_pnl', 0.0) + pnl
                                            else: db_updates['total_realized_pnl'] = u_db.get('total_realized_pnl', 0.0) + pnl
                                            await asyncio.to_thread(update_user_db_safe, user, db_updates)
                                            await asyncio.to_thread(save_option_history_sync, user, state["symbol"], "TEST D1 CALL", "buy", entry_used, curr_opt_price, pnl, is_paper, close_qty)
                                            if state["symbol"] in mem.active_trades and user in mem.active_trades[state["symbol"]]: mem.active_trades[state["symbol"]][user][0]["qty"] = state["total_qty"]
                                        lbl = "(PAPER)" if is_paper else ""
                                        pct_text = "100%" if state["total_qty"] == 0 else "25%"
                                        await log_callback(f"🎯 [TEST D1 PUT {lbl}] Target 2 ({t2_name}) Hit! Booked {pct_text} ({close_qty}x). SL Trailed @ ${state['sl_premium']:.2f}", target_user=user, type_icon="💰", color="#10b981")
                                        if state["total_qty"] <= 0: 
                                            state["stage"], state["avg_entry_premium"], state["first_entry_premium"] = 0, 0.0, 0.0
                                            state["locked_levels"] = {}

                            elif state["stage"] == 11:
                                t3_hit = False
                                t3_name = ""
                                if live_price <= l_d3_p and l_d3_p > 0: 
                                    t3_hit = True
                                    t3_name = "D3 Put"
                                if gap > 0 and curr_opt_price >= (entry_used + (gap * 3.00)):
                                    t3_hit = True
                                    t3_name = "Premium T3 (1:3 Gap)"

                                if t3_hit:
                                    close_qty = state["total_qty"]
                                    success = False
                                    if is_paper: success = True
                                    else:
                                        res = await async_place_option_entry(session, user, state["symbol"], close_qty, "sell", dec_k, dec_s)
                                        if res and res.get("success"): success = True
                                        
                                    if success:
                                        pnl = round((curr_opt_price - entry_used) * close_qty, 2)
                                        async with mem.lock:
                                            db_updates = {}
                                            if is_paper: db_updates['paper_realized_pnl'] = u_db.get('paper_realized_pnl', 0.0) + pnl
                                            else: db_updates['total_realized_pnl'] = u_db.get('total_realized_pnl', 0.0) + pnl
                                            await asyncio.to_thread(update_user_db_safe, user, db_updates)
                                            await asyncio.to_thread(save_option_history_sync, user, state["symbol"], "TEST D1 PUT", "buy", entry_used, curr_opt_price, pnl, is_paper, close_qty)
                                            if state["symbol"] in mem.active_trades and user in mem.active_trades[state["symbol"]]: mem.active_trades[state["symbol"]][user] = []
                                        lbl = "(PAPER)" if is_paper else ""
                                        await log_callback(f"🏆 [TEST D1 PUT {lbl}] Target 3 ({t3_name}) Hit! Fully Closed ({close_qty}x).", target_user=user, type_icon="🏆", color="#10b981")
                                        state["stage"], state["total_qty"], state["initial_qty"], state["avg_entry_premium"], state["first_entry_premium"] = 0, 0, 0, 0.0, 0.0
                                        state["locked_levels"] = {}
                                        continue

                            if state["stage"] == 0 and ce_symbol and not user_coin_busy:
                                opt_price = 0.0
                                for item in chain_list:
                                    if item.get("ce_symbol") == ce_symbol:
                                        opt_price = float(item.get("ce_ltp", 0))
                                        break

                                if LAST_D1_SIDE.get(coin) == "PUT" and live_price <= (d1_p + d_cushion) and d1_p > 0:
                                    trigger_key = f"{coin}_D1_PUT_TEST_ENTRY_{user}"
                                    if current_time - last_trigger_times.get(trigger_key, 0) > 300:
                                        base_qty = get_dynamic_qty(opt_price, is_sell=False, is_avg=False)
                                        success = False
                                        if is_paper: success = True
                                        else:
                                            res = await async_place_option_entry(session, user, ce_symbol, base_qty, "buy", dec_k, dec_s)
                                            if isinstance(res, dict) and res.get("success"): 
                                                success = True
                                            else:
                                                err_msg = str(res.get('error', res)) if isinstance(res, dict) else str(res)
                                                await log_callback(f"❌ [TEST D1 PUT] Order Failed: {err_msg}", target_user=user, type_icon="❌", color="#ef4444")

                                        if success:
                                            state["stage"] = 1
                                            state["total_qty"] = base_qty
                                            state["initial_qty"] = base_qty
                                            state["first_entry_premium"] = opt_price
                                            state["symbol"] = ce_symbol
                                            state["locked_levels"] = {"d1_c": d1_c, "d2_c": d2_c, "d3_c": d3_c, "d1_p": d1_p, "d2_p": d2_p, "d3_p": d3_p}
                                            
                                            ce_delta = 0.50
                                            for item in chain_list:
                                                if item.get("ce_symbol") == ce_symbol:
                                                    ce_delta = abs(float(item.get("ce_delta", 0.50)))
                                                    break
                                            spot_risk = abs(d3_c - live_price) if d3_c > 0 and d3_c != 999999 else 0
                                            state["gap"] = spot_risk * ce_delta if spot_risk > 0 else (opt_price * 0.35)

                                            last_trigger_times[trigger_key] = current_time
                                            user_coin_busy = True 
                                            
                                            lbl = "(PAPER)" if is_paper else ""
                                            await log_callback(f"🎯 [TEST D1 PUT {lbl}] D1 Put Touched! Bought {base_qty}x Lot {ce_symbol} @ ${opt_price:.2f}. Gap Risk: ${state['gap']:.2f} 🔒", target_user=user, type_icon="📈", color="#3b82f6")
                                            async with mem.lock:
                                                if state["symbol"] not in mem.active_trades: mem.active_trades[state["symbol"]] = {}
                                                mem.active_trades[state["symbol"]][user] = [{"is_triggered": True, "entry_price": opt_price, "qty": base_qty, "strategy": "D1 PUT", "sl": d3_p, "targets": {1: d1_c}, "current_stage": 0, "side": "buy"}]

                            elif state["stage"] == 1:
                                if live_price <= (l_d2_p + d_cushion) and l_d2_p > 0:
                                    trigger_key = f"{coin}_D2_PUT_TEST_AVG_{user}"
                                    if current_time - last_trigger_times.get(trigger_key, 0) > 300:
                                        qty_to_add = get_dynamic_qty(curr_opt_price, is_sell=False, is_avg=True)
                                        success = False
                                        if is_paper: success = True
                                        else:
                                            res = await async_place_option_entry(session, user, state["symbol"], qty_to_add, "buy", dec_k, dec_s)
                                            if isinstance(res, dict) and res.get("success"): 
                                                success = True
                                            else:
                                                err_msg = str(res.get('error', res)) if isinstance(res, dict) else str(res)
                                                await log_callback(f"❌ [TEST D1 PUT] Averaging Failed: {err_msg}", target_user=user, type_icon="❌", color="#ef4444")

                                        if success:
                                            old_val = state["total_qty"] * state["first_entry_premium"]
                                            new_val = qty_to_add * curr_opt_price
                                            state["total_qty"] += qty_to_add
                                            state["initial_qty"] = state["total_qty"]
                                            state["avg_entry_premium"] = round((old_val + new_val) / state["total_qty"], 2)
                                            state["stage"] = 2

                                            last_trigger_times[trigger_key] = current_time
                                            lbl = "(PAPER)" if is_paper else ""
                                            await log_callback(f"🔥 [TEST D1 PUT {lbl}] D2 Put Averaging! Added {qty_to_add}x Lots. New Avg Premium: ${state['avg_entry_premium']:.2f}", target_user=user, type_icon="🔥", color="#3b82f6")
                                            async with mem.lock:
                                                if state["symbol"] not in mem.active_trades: mem.active_trades[state["symbol"]] = {}
                                                if user in mem.active_trades[state["symbol"]]:
                                                    mem.active_trades[state["symbol"]][user][0]["qty"] = state["total_qty"]
                                                    mem.active_trades[state["symbol"]][user][0]["entry_price"] = state["avg_entry_premium"]

                        # =========================================================
                        # 🟢 AUTOMATED SYMBOL-WISE SCENARIO EXECUTION (1 to 6) 🟢
                        # =========================================================
                        scenario = int(reversals_data.get("Scenario", 1))
                        signals = get_scenario_based_signals(reversals_data)

                        if scenario in [8, 9]:
                            s_risk = float(reversals_data.get("S_Risk_Val", 0))
                            s_mp = float(reversals_data.get("S_MP_Val", 0))
                            r_risk = float(reversals_data.get("R_Risk_Val", 0))
                            r_mp = float(reversals_data.get("R_MP_Val", 0))
                            
                            if s_risk > 0 and s_mp > 0:
                                signals.append({"s_key": f"SCENARIO_{scenario}", "raw_entry": s_risk, "raw_sl": s_mp, "strategy_name": f"SCENARIO {scenario} (Support Risky Hit)", "side": "buy", "qty_multiplier": 1})
                            if r_risk > 0 and r_mp > 0:
                                signals.append({"s_key": f"SCENARIO_{scenario}", "raw_entry": r_risk, "raw_sl": r_mp, "strategy_name": f"SCENARIO {scenario} (Resistance Risky Hit)", "side": "sell", "qty_multiplier": 1})

                        for signal in signals:
                            scenario_key = signal["s_key"]
                            target_spot_price = signal["raw_entry"]
                            spot_sl_price = signal["raw_sl"]
                            strat_name = signal["strategy_name"]
                            trade_dir = signal["side"]  
                            targets = signal.get("targets", {})
                            qty_multiplier = signal.get("qty_multiplier", 1)

                            ui_scen_num = 1
                            if scenario in [2, 4]: ui_scen_num = 2     
                            elif scenario in [3, 5]: ui_scen_num = 3   
                            elif scenario == 7: ui_scen_num = 4        
                            elif scenario == 6: ui_scen_num = 5        
                            elif scenario in [8, 9]: ui_scen_num = 6   
                            
                            ui_scenario_key = f"SCENARIO_{ui_scen_num}"
                            is_manual_switch_on = u_db.get("strategy_switches", {}).get(ui_scenario_key, False)
                            
                            if not is_manual_switch_on:
                                continue

                            if user_coin_busy:
                                continue

                            already_active = any(t.get("strategy") == strat_name for t in user_active_trades)
                            if already_active:
                                continue

                            cushion = 5.0 if coin == "BTC" else (2.0 if coin == "XAUT" else 1.0)
                            is_triggered = False
                            
                            opt_type = "P" if any(x in strat_name.upper() for x in ["BEARISH", "BLOOD BATH", "RESISTANCE"]) else "C"
                            
                            strike_gap = 200 if coin == "BTC" else 10
                            atm_strike = int(round(live_price / strike_gap) * strike_gap)
                            option_symbol = f"{opt_type}-{coin}-{atm_strike}-{active_expiry}"
                            
                            opt_price = 0.0
                            for item in chain_list:
                                sym_k = "ce_symbol" if opt_type == "C" else "pe_symbol"
                                ltp_k = "ce_ltp" if opt_type == "C" else "pe_ltp"
                                if item.get(sym_k) == option_symbol:
                                    opt_price = float(item.get(ltp_k, 0))
                                    break
                            
                            final_qty = get_dynamic_qty(opt_price, is_sell=False, is_avg=(qty_multiplier > 1))
                            
                            if target_spot_price > 0 and spot_sl_price > 0:
                                if opt_type == "C" and live_price <= (target_spot_price + cushion) and live_price > spot_sl_price: is_triggered = True
                                elif opt_type == "P" and live_price >= (target_spot_price - cushion) and live_price < spot_sl_price: is_triggered = True
                                
                            if is_triggered:
                                trigger_key = f"{coin}_{scenario_key}_{user}"
                                last_trigger_time = TRIGGERED_LEVELS[coin].get(trigger_key, 0)
                                
                                if current_time - last_trigger_time > 300:
                                    success = False
                                    if is_paper:
                                        success = True
                                    else:
                                        res = await async_place_option_entry(session, user, option_symbol, final_qty, "buy", dec_k, dec_s)
                                        if isinstance(res, dict) and res.get("success"): success = True
                                        else:
                                            err_msg = str(res.get('error', res))
                                            await log_callback(f"❌ Option Order Failed on {option_symbol}: {err_msg}", target_user=user, type_icon="❌", color="#ef4444")
                                            TRIGGERED_LEVELS[coin][trigger_key] = current_time

                                    if success:
                                        TRIGGERED_LEVELS[coin][trigger_key] = current_time
                                        user_coin_busy = True 
                                        
                                        # --- New GAP Logic for Scenario trades ---
                                        delta_val = 0.50
                                        for item in chain_list:
                                            if item.get("ce_symbol") == option_symbol or item.get("pe_symbol") == option_symbol:
                                                delta_val = abs(float(item.get("ce_delta", 0.50)) if opt_type == "C" else float(item.get("pe_delta", 0.50)))
                                                break
                                        spot_gap = abs(target_spot_price - spot_sl_price)
                                        opt_gap = spot_gap * delta_val if spot_gap > 0 else (opt_price * 0.35)

                                        lbl = "(PAPER)" if is_paper else ""
                                        await log_callback(f"🎯 [AUTO-EXECUTION] {strat_name} MET {lbl}! Spot @ ${live_price:,.2f}. SL @ ${spot_sl_price:,.2f}", target_user=user, type_icon="🎯", color="#f59e0b")
                                        await log_callback(f"✅ Executed {option_symbol} (Qty: {final_qty}) | Gap Risk: ${opt_gap:.2f}", target_user=user, type_icon="💸", color="#10b981")

                                        if user not in ACTIVE_OPTION_TRADES[coin]: ACTIVE_OPTION_TRADES[coin][user] = []
                                        
                                        ACTIVE_OPTION_TRADES[coin][user].append({
                                            "opt_symbol": option_symbol, 
                                            "sl_spot": spot_sl_price, 
                                            "tp1_spot": targets.get(1, 0),
                                            "tp2_spot": targets.get(2, 0),
                                            "entry_spot": target_spot_price,
                                            "qty": final_qty, 
                                            "trade_dir": "buy", 
                                            "is_paper": is_paper, 
                                            "entry_price": opt_price, 
                                            "strategy": strat_name,
                                            "stage": 0,
                                            "gap": opt_gap
                                        })
                                        
                                        async with mem.lock:
                                            mem.active_trades.setdefault(option_symbol, {})[user] = [{
                                                "is_triggered": True, 
                                                "entry_price": round(opt_price if opt_price > 0 else live_price, 2), 
                                                "qty": final_qty, "strategy": strat_name, "sl": spot_sl_price, 
                                                "targets": {1: targets.get(1, 0), 2: targets.get(2, 0)}, "current_stage": 0,
                                                "side": "buy"
                                            }]
                                    
        except Exception as e:
            pass
        await asyncio.sleep(1)
