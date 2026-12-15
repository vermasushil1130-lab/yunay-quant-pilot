# options_engine.py

import requests
import pandas as pd
import time
import random
import re
import asyncio
import socket
import requests.packages.urllib3.util.connection as urllib3_cn
from datetime import datetime

# 🔥 THE IPV4 HACK TO FIX RENDER CLOUD DEPLOYMENT BLOCK 🔥
def allowed_gai_family(): return socket.AF_INET
urllib3_cn.allowed_gai_family = allowed_gai_family

PREV_PCT_CACHE = {}
STATE_CACHE = {}
PREV_OI_CACHE = {} 
HISTORY_LOGS = {"BTC": [], "ETH": [], "XAUT": []}

def format_inr(num):
    try:
        s = str(abs(int(float(num))))
        if len(s) <= 3: return s
        res = s[-3:]
        s = s[:-3]
        while len(s) > 2:
            res = s[-2:] + "," + res
            s = s[:-2]
        return s + "," + res
    except:
        return "0"

def safe_float(val):
    try: return float(val) if val is not None else 0.0
    except: return 0.0

def calculate_state(df, column_name, side, atm_strike):
    if df.empty: return "STRONG", 0, 0
    if side == "CE": valid_df = df[df['Strike'] >= atm_strike].copy()
    else: valid_df = df[df['Strike'] <= atm_strike].copy()
    if valid_df.empty: return "STRONG", 0, 0
    
    max_val = valid_df[column_name].max()
    if max_val == 0: return "STRONG", 0, 0
    
    base = valid_df.loc[valid_df[column_name] == max_val, 'Strike'].values[0]
    vals = sorted([v for v in valid_df[column_name].unique() if v > 0], reverse=True)
    sec_max = vals[1] if len(vals) > 1 else 0
    state, target = "STRONG", 0
    
    if sec_max >= 0.75 * max_val:
        target = valid_df.loc[valid_df[column_name] == sec_max, 'Strike'].values[0]
        state = "WTT" if target > base else "WTB"
        
    return state, base, target

def get_combined_side_state(vol_state, vol_base, vol_tgt, oi_state, oi_base, oi_tgt, side, atm_strike):
    if vol_base == 0 and oi_base == 0: return "STRONG", 0, 0
    if vol_base == 0: return oi_state, oi_base, oi_tgt
    if oi_base == 0: return vol_state, vol_base, vol_tgt

    if vol_base == oi_base:
        final_base = vol_base
        if vol_state == "STRONG" and oi_state == "STRONG": final_state, final_tgt = "STRONG", 0
        elif vol_state == "WTT" and oi_state == "STRONG": final_state, final_tgt = "WTT", vol_tgt
        elif vol_state == "STRONG" and oi_state == "WTT": final_state, final_tgt = "WTT", oi_tgt
        elif vol_state == "WTB" and oi_state == "STRONG": final_state, final_tgt = "WTB", vol_tgt
        elif vol_state == "STRONG" and oi_state == "WTB": final_state, final_tgt = "WTB", oi_tgt
        else: final_state, final_tgt = vol_state, vol_tgt 
    else:
        dist_vol = abs(vol_base - atm_strike)
        dist_oi = abs(oi_base - atm_strike)
        
        if dist_vol <= dist_oi:
            final_base = vol_base
            final_state = vol_state
            final_tgt = vol_tgt
        else:
            final_base = oi_base
            final_state = oi_state
            final_tgt = oi_tgt
            
    return final_state, final_base, final_tgt

def generate_html_for_expiry(df_raw, live_price, selected_symbol, selected_expiry, new_logs=None, is_main=False):
    global PREV_PCT_CACHE, STATE_CACHE, PREV_OI_CACHE, HISTORY_LOGS
    
    df_filtered = df_raw[df_raw["Expiry"] == selected_expiry]
    ce_df = df_filtered[df_filtered["Type"] == "CE"][["Strike", "IV", "Delta", "LTP", "OI", "Volume"]]
    ce_df.columns = ["Strike", "CE_I.V.", "CE_Delta", "CE_LTP", "CE_OI", "CE_VOL"]
    pe_df = df_filtered[df_filtered["Type"] == "PE"][["Strike", "LTP", "Volume", "OI", "Delta", "IV"]]
    pe_df.columns = ["Strike", "PE_LTP", "PE_VOL", "PE_OI", "PE_Delta", "PE_I.V."]
    
    oc_df = pd.merge(ce_df, pe_df, on="Strike", how="outer").fillna(0.0)
    oc_df['Strike'] = oc_df['Strike'].astype(float).round(2)
    oc_df = oc_df.sort_values('Strike').reset_index(drop=True)

    if len(oc_df) > 1:
        diffs = oc_df['Strike'].diff().dropna()
        valid_diffs = diffs[diffs > 0]
        strike_gap = valid_diffs.min() if not valid_diffs.empty else (200 if selected_symbol == "BTC" else 10)
    else: strike_gap = 200 if selected_symbol == "BTC" else 10

    atm_center = round(live_price / strike_gap) * strike_gap if live_price > 0 else (float(oc_df['Strike'].median()) if not oc_df.empty else 0)
    min_strike = atm_center - (strike_gap * 25)
    max_strike = atm_center + (strike_gap * 25)

    complete_strikes_list = []
    curr_strike = min_strike
    while curr_strike <= max_strike + 0.1:
        complete_strikes_list.append(round(curr_strike, 2))
        curr_strike += strike_gap
        
    complete_strikes = pd.DataFrame({'Strike': complete_strikes_list})
    oc_df = pd.merge(complete_strikes, oc_df, on="Strike", how="left")
    
    cols_to_interpolate = ['CE_Delta', 'CE_LTP', 'PE_Delta', 'PE_LTP', 'CE_VOL', 'PE_VOL', 'CE_OI', 'PE_OI']
    for col in cols_to_interpolate:
        if col in oc_df.columns:
            s = oc_df[col].replace(0.0, float('nan'))
            first_valid = s.first_valid_index()
            last_valid = s.last_valid_index()
            if first_valid is not None and last_valid is not None:
                s.loc[first_valid:last_valid] = s.loc[first_valid:last_valid].interpolate(method='linear', limit=3)
            oc_df[col] = s.fillna(0.0)

    def calc_oi_change(strike, current_oi, side):
        global PREV_OI_CACHE
        cache_key = f"{selected_symbol}_{selected_expiry}_{side}_{strike}"
        prev_oi = PREV_OI_CACHE.get(cache_key, current_oi)
        oi_change = current_oi - prev_oi
        PREV_OI_CACHE[cache_key] = current_oi
        return oi_change

    oc_df['CE_OI_Chg'] = oc_df.apply(lambda row: calc_oi_change(row['Strike'], row['CE_OI'], 'CE'), axis=1)
    oc_df['PE_OI_Chg'] = oc_df.apply(lambda row: calc_oi_change(row['Strike'], row['PE_OI'], 'PE'), axis=1)
    
    oc_df['CE_LTP_next'] = oc_df['CE_LTP'].shift(-1)
    oc_df['CE_Delta_next'] = oc_df['CE_Delta'].shift(-1)
    oc_df['PE_LTP_prev'] = oc_df['PE_LTP'].shift(1)
    oc_df['PE_Delta_prev'] = oc_df['PE_Delta'].shift(1)

    def calc_call_reversal_excel(row):
        ce_ltp_next = float(row['CE_LTP_next']) if not pd.isna(row['CE_LTP_next']) else 0.0
        ce_delta_next = float(row['CE_Delta_next']) if not pd.isna(row['CE_Delta_next']) else 0.0
        if ce_delta_next == 0.0: return float(row['Strike']) + strike_gap
        pe_ltp_curr = float(row['PE_LTP'])      
        pe_delta_curr = float(row['PE_Delta'])  
        delta_diff = ce_delta_next - pe_delta_curr
        if abs(delta_diff) < 0.0001: delta_diff = 0.0001
        return live_price + ((pe_ltp_curr - ce_ltp_next) / delta_diff)

    def calc_put_reversal_excel(row):
        pe_ltp_prev = float(row['PE_LTP_prev']) if not pd.isna(row['PE_LTP_prev']) else 0.0
        pe_delta_prev = float(row['PE_Delta_prev']) if not pd.isna(row['PE_Delta_prev']) else 0.0
        if pe_delta_prev == 0.0: return float(row['Strike']) - strike_gap
        ce_ltp_curr = float(row['CE_LTP'])      
        ce_delta_curr = float(row['CE_Delta'])  
        delta_diff = ce_delta_curr - pe_delta_prev
        if abs(delta_diff) < 0.0001: delta_diff = 0.0001
        return live_price - ((ce_ltp_curr - pe_ltp_prev) / delta_diff)

    oc_df['CE_Raw_Rev'] = oc_df.apply(calc_call_reversal_excel, axis=1)
    oc_df['PE_Raw_Rev'] = oc_df.apply(calc_put_reversal_excel, axis=1)

    def get_ce_rev_value(strike_val):
        row = oc_df[oc_df['Strike'] == round(float(strike_val), 2)]
        if not row.empty: return float(row['CE_Raw_Rev'].values[0])
        return float(strike_val)

    def get_pe_rev_value(strike_val):
        row = oc_df[oc_df['Strike'] == round(float(strike_val), 2)]
        if not row.empty: return float(row['PE_Raw_Rev'].values[0])
        return float(strike_val)

    wide_range_df = oc_df[(oc_df['Strike'] >= atm_center - (strike_gap * 15)) & (oc_df['Strike'] <= atm_center + (strike_gap * 15))]

    ce_vol_state, ce_vol_base, ce_vol_tgt = calculate_state(wide_range_df, 'CE_VOL', "CE", atm_center)
    ce_oi_state, ce_oi_base, ce_oi_tgt = calculate_state(wide_range_df, 'CE_OI', "CE", atm_center)
    ce_state, ce_base, ce_target = get_combined_side_state(ce_vol_state, ce_vol_base, ce_vol_tgt, ce_oi_state, ce_oi_base, ce_oi_tgt, "CE", atm_center)

    pe_vol_state, pe_vol_base, pe_vol_tgt = calculate_state(wide_range_df, 'PE_VOL', "PE", atm_center)
    pe_oi_state, pe_oi_base, pe_oi_tgt = calculate_state(wide_range_df, 'PE_OI', "PE", atm_center)
    pe_state, pe_base, pe_target = get_combined_side_state(pe_vol_state, pe_vol_base, pe_vol_tgt, pe_oi_state, pe_oi_base, pe_oi_tgt, "PE", atm_center)

    # 🔥 RESTORED FULL 1 TO 9 COA 1.0 SCENARIOS MAPPING 🔥
    scenario = 1
    if pe_state == "STRONG" and ce_state == "STRONG": scenario = 1         
    elif pe_state == "STRONG" and ce_state == "WTB": scenario = 2          
    elif pe_state == "STRONG" and ce_state == "WTT": scenario = 3          
    elif pe_state == "WTB" and ce_state == "STRONG": scenario = 4          
    elif pe_state == "WTT" and ce_state == "STRONG": scenario = 5          
    elif pe_state == "WTB" and ce_state == "WTB": scenario = 6             
    elif pe_state == "WTT" and ce_state == "WTT": scenario = 7             
    elif pe_state == "WTB" and ce_state == "WTT": scenario = 8             
    elif pe_state == "WTT" and ce_state == "WTB": scenario = 9             

    # 🔥 BANNER TEXT MAPPING 🔥
    if scenario == 1: trend_class, trend_text = "trend-neutral", f"{selected_symbol} IS NEUTRAL"
    elif scenario in [2, 4]: trend_class, trend_text = "trend-slight-bearish", f"{selected_symbol} IS SLIGHT BEARISH"
    elif scenario in [3, 5]: trend_class, trend_text = "trend-slight-bullish", f"{selected_symbol} IS SLIGHT BULLISH"
    elif scenario == 6: trend_class, trend_text = "trend-blood-bath", f"{selected_symbol} IS IN BLOOD BATH"
    elif scenario == 7: trend_class, trend_text = "trend-bull-run", f"{selected_symbol} IS IN BULL RUN"
    elif scenario in [8, 9]: trend_class, trend_text = "trend-neutral", f"{selected_symbol} IS BOTH SIDE RISKY"
    else: trend_class, trend_text = "trend-neutral", f"{selected_symbol} IS NEUTRAL"

    def get_status_text(side, current_base, current_state, symbol):
        cache_base_key = f"{symbol}_{side}_BASE"
        cache_state_key = f"{symbol}_{side}_STATE"
        cache_shift_key = f"{symbol}_{side}_SHIFT"
        cache_trans_key = f"{symbol}_{side}_TRANS"
        cache_soc_time_key = f"{symbol}_{side}_SOC_TIME" 

        prev_base = STATE_CACHE.get(cache_base_key)
        if prev_base is None: 
            STATE_CACHE[cache_base_key] = current_base
            prev_base = current_base

        shift_msg = STATE_CACHE.get(cache_shift_key, "")
        trans_msg = STATE_CACHE.get(cache_trans_key, "")
        just_shifted = False

        if current_base != prev_base:
            shift_msg = "Shifted from Bottom to Top" if current_base > prev_base else "Shifted from Top to Bottom"
            STATE_CACHE[cache_shift_key] = shift_msg
            STATE_CACHE[cache_base_key] = current_base
            STATE_CACHE[cache_trans_key] = ""
            STATE_CACHE[cache_soc_time_key] = time.time() 
            just_shifted = True

        prev_state = STATE_CACHE.get(cache_state_key, current_state)
        
        if current_state in ["WTT", "WTB"] and prev_state != current_state:
            STATE_CACHE[cache_soc_time_key] = time.time()
            
        soc_start_time = STATE_CACHE.get(cache_soc_time_key, time.time())
        time_elapsed = time.time() - soc_start_time
        is_soc = time_elapsed >= 3600

        if shift_msg or just_shifted:
            current_text = shift_msg
            if current_state in ["STRONG", "WTT", "WTB"]:
                STATE_CACHE[cache_shift_key] = ""
                
        if not STATE_CACHE.get(cache_shift_key): 
            if current_state == "WTT":
                if is_soc: current_text = "BEARISH SOC (1 HR)" if side == "CE" else "BULLISH SOC (1 HR)"
                else: current_text = "WEAK TOWARDS TOP"
                STATE_CACHE[cache_trans_key] = ""
            elif current_state == "WTB":
                if is_soc: current_text = "BEARISH SOC (1 HR)" if side == "CE" else "BULLISH SOC (1 HR)"
                else: current_text = "WEAK TOWARDS BOTTOM"
                STATE_CACHE[cache_trans_key] = ""
            else: 
                if prev_state == "WTT" or trans_msg == "WTT TO STRONG": 
                    current_text = "WTT TO STRONG"
                    STATE_CACHE[cache_trans_key] = "WTT TO STRONG"
                elif prev_state == "WTB" or trans_msg == "WTB TO STRONG": 
                    current_text = "WTB TO STRONG"
                    STATE_CACHE[cache_trans_key] = "WTB TO STRONG"
                else: 
                    current_text = "STRONG"
                    STATE_CACHE[cache_trans_key] = ""

        STATE_CACHE[cache_state_key] = current_state
        return current_text, shift_msg, just_shifted

    res_subtext, ce_shift_msg, ce_just_shifted = get_status_text("CE", ce_base, ce_state, selected_symbol)
    sup_subtext, pe_shift_msg, pe_just_shifted = get_status_text("PE", pe_base, pe_state, selected_symbol)

    res_text = f"RESISTANCE {ce_base:,.0f}" if ce_state == "STRONG" else f"RESISTANCE {ce_base:,.0f} - {ce_state} - {ce_target:,.0f}"
    sup_text = f"SUPPORT {pe_base:,.0f}" if pe_state == "STRONG" else f"SUPPORT {pe_base:,.0f} - {pe_state} - {pe_target:,.0f}"

    c_risk_str = ce_base if ce_state == "STRONG" else ce_target
    c_mod_str = c_risk_str + strike_gap         
    c_mp_str = c_risk_str + (strike_gap * 2)    
    p_risk_str = pe_base if pe_state == "STRONG" else pe_target
    p_mod_str = p_risk_str - strike_gap         
    p_mp_str = p_risk_str - (strike_gap * 2)    

    ce_risky = get_ce_rev_value(c_risk_str)
    ce_moderate = get_ce_rev_value(c_mod_str)
    ce_mp = get_ce_rev_value(c_mp_str)
    pe_risky = get_pe_rev_value(p_risk_str)
    pe_moderate = get_pe_rev_value(p_mod_str)
    pe_mp = get_pe_rev_value(p_mp_str)
    ce_mg = pe_risky; pe_mg = ce_risky  
    ce_risky_minus_1 = get_ce_rev_value(c_risk_str - strike_gap)
    pe_risky_plus_1 = get_pe_rev_value(p_risk_str + strike_gap)

    if is_main:
        state_sig_key = f"{selected_symbol}_SIG"
        current_sig = f"{ce_state}_{ce_base}_{pe_state}_{pe_base}_{scenario}"
        now_ts = time.time()
        last_log_ts = STATE_CACHE.get(f"{selected_symbol}_LAST_LOG_TS", 0)
        
        if STATE_CACHE.get(state_sig_key) != current_sig:
            if (now_ts - last_log_ts) >= 60:
                STATE_CACHE[state_sig_key] = current_sig
                STATE_CACHE[f"{selected_symbol}_LAST_LOG_TS"] = now_ts
                direction = "Bullish" if scenario in [3, 5, 7] else ("Bearish" if scenario in [2, 4, 6] else "Neutral")
                now_str = datetime.now().strftime("%H:%M:%S")
                
                HISTORY_LOGS[selected_symbol].insert(0, {
                    "time": now_str,
                    "spot_price": float(live_price), 
                    "scenario": str(scenario),
                    "support_resistance_text": f"S: {pe_base:,.0f} | R: {ce_base:,.0f}", 
                    "shifted": f"S: {sup_subtext} | R: {res_subtext}", 
                    "direction": direction,
                    "spot_reversal": f"EOS: {pe_risky:.2f}\nEOS +1: {pe_moderate:.2f}\nEOS -1: {pe_risky_plus_1:.2f}",
                    "future_reversal": f"EOR: {ce_risky:.2f}\nEOR +1: {ce_moderate:.2f}\nEOR -1: {ce_risky_minus_1:.2f}",
                    "fno_price": float(live_price)
                })
                HISTORY_LOGS[selected_symbol] = HISTORY_LOGS[selected_symbol][:30]

    ui_ce_mod = f"${ce_moderate:,.2f}" if ce_moderate > 0 else "NA"
    ui_ce_risk = f"${ce_risky:,.2f}" if ce_risky > 0 else "NA"
    ui_ce_mp = f"${ce_mp:,.2f}" if ce_mp > 0 else "NA"
    ui_ce_mg = f"${ce_mg:,.2f}" if ce_mg > 0 else "NA"
    ui_pe_mod = f"${pe_moderate:,.2f}" if pe_moderate > 0 else "NA"
    ui_pe_risk = f"${pe_risky:,.2f}" if pe_risky > 0 else "NA"
    ui_pe_mp = f"${pe_mp:,.2f}" if pe_mp > 0 else "NA"
    ui_pe_mg = f"${pe_mg:,.2f}" if pe_mg > 0 else "NA"

    if scenario == 7: ui_ce_mod = ui_ce_risk = ui_ce_mp = ui_ce_mg = "Break Out"
    elif scenario in [3, 5]: ui_ce_mod = ui_ce_mp = "Break Out"
    if scenario == 6: ui_pe_mod = ui_pe_risk = ui_pe_mp = ui_pe_mg = "Break Down"
    elif scenario in [2, 4]: ui_pe_mod = ui_pe_mp = "Break Down"

    ce_d_lines = []
    valid_ce_revs = [float(x) for x in oc_df['CE_Raw_Rev'].dropna() if float(x) >= live_price]
    valid_ce_revs.sort() 
    for val in valid_ce_revs:
        if val not in ce_d_lines: ce_d_lines.append(val)
        if len(ce_d_lines) == 3: break
    while len(ce_d_lines) < 3:
        last_val = ce_d_lines[-1] if ce_d_lines else live_price
        ce_d_lines.append(last_val + strike_gap)

    pe_d_lines = []
    valid_pe_revs = [float(x) for x in oc_df['PE_Raw_Rev'].dropna() if float(x) <= live_price]
    valid_pe_revs.sort(reverse=True) 
    for val in valid_pe_revs:
        if val not in pe_d_lines: pe_d_lines.append(val)
        if len(pe_d_lines) == 3: break
    while len(pe_d_lines) < 3:
        last_val = pe_d_lines[-1] if pe_d_lines else live_price
        pe_d_lines.append(last_val - strike_gap)

    # 🔥 NAYA ADDITION: "CE_Base" aur "PE_Base" jo trade engine ko bataayega 100% Strike kahan hai 🔥
    raw_reversals = {
        "R_Mod_Val": float(ce_moderate), "R_Mod_UI": ui_ce_mod, "R_Risk_Val": float(ce_risky), "R_Risk_UI": ui_ce_risk,
        "R_MP_Val": float(ce_mp), "R_MP_UI": ui_ce_mp, "R_MG_Val": float(ce_mg), "R_MG_UI": ui_ce_mg,
        "S_Mod_Val": float(pe_moderate), "S_Mod_UI": ui_pe_mod, "S_Risk_Val": float(pe_risky), "S_Risk_UI": ui_pe_risk,
        "S_MP_Val": float(pe_mp), "S_MP_UI": ui_pe_mp, "S_MG_Val": float(pe_mg), "S_MG_UI": ui_pe_mg, "Scenario": scenario,
        "D_Calls": ce_d_lines, "D_Puts": pe_d_lines,
        "CE_Base": float(ce_base), "PE_Base": float(pe_base) 
    }

    oc_df['CE_S-REV'] = oc_df.apply(lambda row: "Break Out" if float(row['CE_Raw_Rev']) < live_price else f"${float(row['CE_Raw_Rev']):,.2f}", axis=1)
    oc_df['PE_S-REV'] = oc_df.apply(lambda row: "Break Down" if float(row['PE_Raw_Rev']) > live_price else f"${float(row['PE_Raw_Rev']):,.2f}", axis=1)

    highlights = {}
    for c in ['CE_OI', 'CE_VOL', 'PE_OI', 'PE_VOL']:
        side = "CE" if "CE" in c else "PE"
        valid_df = wide_range_df[wide_range_df['Strike'] >= atm_center] if side == "CE" else wide_range_df[wide_range_df['Strike'] <= atm_center]
        vals = sorted([v for v in valid_df[c].unique() if v > 0], reverse=True)
        highlights[c] = {'max': vals[0] if len(vals) > 0 else None, 'sec_max': vals[1] if len(vals) > 1 else None}
        
    oi_chg_highlights = {}
    for c in ['CE_OI_Chg', 'PE_OI_Chg']:
        vals = oc_df[c].dropna().unique()
        oi_chg_highlights[c] = {'max': vals.max(), 'min': vals.min()} if len(vals) > 0 else {'max': None, 'min': None}

    spot_labels = {}
    for c in ['CE_OI', 'CE_VOL', 'PE_OI', 'PE_VOL']:
        max_val, sec_max = highlights[c].get('max'), highlights[c].get('sec_max')
        cache_key = f"{selected_symbol}_{selected_expiry}_{c}"
        side = "CE" if "CE" in c else "PE"
        valid_df = wide_range_df[wide_range_df['Strike'] >= atm_center] if side == "CE" else wide_range_df[wide_range_df['Strike'] <= atm_center]
        
        if max_val and sec_max and sec_max >= 0.75 * max_val:
            pct = (sec_max / max_val) * 100
            strike_max = valid_df.loc[valid_df[c] == max_val, 'Strike'].values[0]
            strike_sec_max = valid_df.loc[valid_df[c] == sec_max, 'Strike'].values[0]
            label_prefix = "WTT" if strike_sec_max > strike_max else "WTB"
            prev_pct = PREV_PCT_CACHE.get(cache_key, pct)
            val_color, arrow = ("#10b981", "&#8599;") if pct >= prev_pct else ("#ef4444", "&#8600;")
            PREV_PCT_CACHE[cache_key] = pct
            spot_labels[c] = f"""<span style="background-color: white; border: 1.5px solid black; padding: 3px 8px; font-size: 13px; color: black; font-weight: 900; border-radius: 4px; box-shadow: 0 2px 4px rgba(0,0,0,0.15); display: inline-block;">{label_prefix} <span style="color: {val_color};">{pct:.2f}% {arrow}</span></span>"""
        else: spot_labels[c] = f"""<span style="background-color: white; border: 1.5px solid black; padding: 3px 8px; font-size: 13px; color: black; font-weight: 900; border-radius: 4px; box-shadow: 0 2px 4px rgba(0,0,0,0.15); display: inline-block;">STRONG</span>"""

    def create_badge(text):
        if not text or text == "STRONG": return ""
        if "WTB TO STRONG" in text: bg_color, text_color, border_color = "#4caf50", "white", "#388e3c"  
        elif "WTT TO STRONG" in text: bg_color, text_color, border_color = "#f8bbd0", "black", "#f48fb1"  
        elif "Shifted" in text: bg_color, text_color, border_color = "#4caf50", "white", "#388e3c"  
        elif "SOC" in text: bg_color, text_color, border_color = "#9c27b0", "white", "#7b1fa2" 
        else: bg_color, text_color, border_color = "#ffeb3b", "black", "#fbc02d"  
        return f'<div style="background-color: {bg_color}; color: {text_color}; padding: 4px 12px; border-radius: 4px; font-size: 11px; margin-top: 5px; display: inline-block; font-weight: 900; box-shadow: 0 1px 3px rgba(0,0,0,0.3); border: 1px solid {border_color}; text-transform: uppercase;">{text}</div>'

    res_badge_html = create_badge(res_subtext)
    sup_badge_html = create_badge(sup_subtext)

    display_df = oc_df[(oc_df['Strike'] >= atm_center - (strike_gap * 15)) & (oc_df['Strike'] <= atm_center + (strike_gap * 15))].copy()
    display_df.reset_index(drop=True, inplace=True) 
    
    display_df = display_df[["CE_Delta", "CE_LTP", "CE_OI_Chg", "CE_OI", "CE_VOL", "CE_S-REV", "Strike", "PE_S-REV", "PE_VOL", "PE_OI", "PE_OI_Chg", "PE_LTP", "PE_Delta"]]
    formatted_df = display_df.copy()

    for col in formatted_df.columns:
        if col in ['CE_OI', 'CE_VOL', 'PE_OI', 'PE_VOL']:
            max_val, sec_max = highlights[col].get('max'), highlights[col].get('sec_max')
            def format_oi_vol(val):
                sub_color, val_color = "#555555", "inherit"
                if val > 0 and max_val:
                    if val == max_val: sub_color = val_color = "#ffffff" if col in ['CE_OI', 'PE_OI'] else "#000000"
                    elif val == sec_max and val >= 0.75 * max_val: sub_color = val_color = "#000000"
                pct = (val / max_val * 100) if max_val else 0
                return f"<span style='color:{val_color}; font-weight:bold;'>${format_inr(val)}</span><br><span style='font-size:11px; color:{sub_color};'>{pct:.2f}%</span>"
            formatted_df[col] = display_df[col].apply(format_oi_vol)
        elif col in ['CE_OI_Chg', 'PE_OI_Chg']:
            max_val, min_val = oi_chg_highlights[col].get('max'), oi_chg_highlights[col].get('min')
            def format_oi_chg(val):
                is_highlighted = (val != 0) and ((max_val is not None and val == max_val) or (min_val is not None and val == min_val))
                color = "#ffffff" if is_highlighted else ("#43a047" if val > 0 else ("#e53935" if val < 0 else "#555555"))
                sign_str = "+$" if val >= 0 else "-$"
                return f"<span style='color: {color}; font-weight: bold;'>{sign_str}{format_inr(abs(val))}</span>"
            formatted_df[col] = display_df[col].apply(format_oi_chg)
        elif col in ['CE_LTP', 'PE_LTP']: formatted_df[col] = display_df[col].apply(lambda x: f"${x:,.2f}") 
        elif col in ['CE_S-REV', 'PE_S-REV']: pass 
        elif col == 'Strike': formatted_df[col] = display_df[col].apply(lambda x: f"${x:,.0f}")
        elif 'Delta' in col or 'I.V.' in col: formatted_df[col] = display_df[col].apply(lambda x: f"{x:.4f}")
        else: formatted_df[col] = display_df[col].apply(lambda x: f"${x:,.2f}" if isinstance(x, (int, float)) else str(x))

    styles_df = pd.DataFrame('', index=formatted_df.index, columns=formatted_df.columns)
    for i, row in display_df.iterrows():
        strike_val = row['Strike']
        ce_bg = '#ffecb3' if strike_val < live_price else '#ffffff' 
        pe_bg = '#ffecb3' if strike_val > live_price else '#ffffff' 
        for col in formatted_df.columns:
            if col.startswith('CE_'): styles_df.loc[i, col] = f'background-color: {ce_bg}; color: #333; font-weight: 500; border: 1px solid #c0c0c0;'
            elif col.startswith('PE_'): styles_df.loc[i, col] = f'background-color: {pe_bg}; color: #333; font-weight: 500; border: 1px solid #c0c0c0;'
            elif col == 'Strike': styles_df.loc[i, col] = 'background-color: #f57c00; color: white; font-weight: 900; font-size: 14px; border: 1px solid #c0c0c0;'
        
        for c in ['CE_OI', 'CE_VOL', 'PE_OI', 'PE_VOL', 'CE_OI_Chg', 'PE_OI_Chg']:
            if c in display_df.columns:
                cell_val = row[c]
                if c in ['CE_OI', 'PE_OI']:
                    max_val, sec_max = highlights[c].get('max'), highlights[c].get('sec_max')
                    bg_max = '#e91e63' if c == 'CE_OI' else '#1b5e20'
                    if cell_val > 0 and max_val:
                        if cell_val == max_val: styles_df.loc[i, c] = f'background-color: {bg_max}; color: white; font-weight: 900; border: 1px solid #c0c0c0;' 
                        elif cell_val == sec_max and cell_val >= (0.75 * max_val): styles_df.loc[i, c] = 'background-color: #fff176; color: black; font-weight: 900; border: 1px solid #c0c0c0;' 
                elif c in ['CE_OI_Chg', 'PE_OI_Chg']:
                    max_val, min_val = oi_chg_highlights[c].get('max'), oi_chg_highlights[c].get('min')
                    c_max = '#ef4444' if c == 'CE_OI_Chg' else '#10b981'
                    c_min = '#10b981' if c == 'CE_OI_Chg' else '#ef4444'
                    
                    if cell_val != 0: 
                        if max_val is not None and cell_val == max_val: styles_df.loc[i, c] = f'background-color: {c_max}; color: white; font-weight: 900; border: 1px solid #c0c0c0;' 
                        elif min_val is not None and cell_val == min_val: styles_df.loc[i, c] = f'background-color: {c_min}; color: white; font-weight: 900; border: 1px solid #c0c0c0;' 
                elif c in ['CE_VOL', 'PE_VOL']:
                    max_val, sec_max = highlights[c].get('max'), highlights[c].get('sec_max')
                    if cell_val > 0 and max_val:
                        if cell_val == max_val: styles_df.loc[i, c] = 'background-color: #81c784; color: black; font-weight: 900; border: 1px solid #c0c0c0;' 
                        elif cell_val == sec_max and cell_val >= (0.75 * max_val): styles_df.loc[i, c] = 'background-color: #fff176; color: black; font-weight: 900; border: 1px solid #c0c0c0;' 

    total_ce_oi = display_df['CE_OI'].sum()
    total_ce_vol = display_df['CE_VOL'].sum()
    total_pe_vol = display_df['PE_VOL'].sum()
    total_pe_oi = display_df['PE_OI'].sum()
    total_ce_oi_chg = display_df['CE_OI_Chg'].sum()
    total_pe_oi_chg = display_df['PE_OI_Chg'].sum()
    pe_ce_oi_chg_diff = total_pe_oi_chg - total_ce_oi_chg

    spot_row = {col: "" for col in formatted_df.columns}; spot_row['Strike'] = f"SPOT<br>${live_price:,.2f}"
    spot_style = {col: "" for col in styles_df.columns}
    total_row = {col: "" for col in formatted_df.columns}; total_style = {col: "" for col in styles_df.columns}

    total_row['CE_OI'] = f"Total<br><span style='color: #424242'>${format_inr(total_ce_oi)}</span>"
    total_row['CE_VOL'] = f"Total<br><span style='color: #424242'>${format_inr(total_ce_vol)}</span>"
    total_row['PE_VOL'] = f"Total<br><span style='color: #424242'>${format_inr(total_pe_vol)}</span>"
    total_row['PE_OI'] = f"Total<br><span style='color: #424242'>${format_inr(total_pe_oi)}</span>"

    diff_color = "#4caf50" if pe_ce_oi_chg_diff >= 0 else "#ef5350"
    arrow = "&#9650;" if pe_ce_oi_chg_diff >= 0 else "&#9660;"
    total_row['Strike'] = f"PE-CE<br>OI Chg<br><span style='color:{diff_color}'>${format_inr(pe_ce_oi_chg_diff)} {arrow}</span>"

    for col in formatted_df.columns: total_style[col] = 'background-color: #f5f5f5; color: #333; font-size: 11px; font-weight: 900; border: 1px solid #c0c0c0; border-top: 2px solid #999;'
    total_style['Strike'] = 'background-color: #f57c00; color: white; font-weight: 900; font-size: 12px; border: 1px solid #c0c0c0; border-top: 2px solid #999;'

    formatted_df.loc[len(formatted_df)] = spot_row; styles_df.loc[len(styles_df)] = spot_style
    formatted_df.loc[len(formatted_df)] = total_row; styles_df.loc[len(styles_df)] = total_style
    
    def sort_helper(val):
        if 'SPOT' in str(val): return float(live_price) + 0.001 
        if 'PE-CE' in str(val) or 'OI Chg' in str(val): return 9999999999.0 
        try: return float(str(val).replace('$', '').replace(',', '').replace('<br>', ' ').split()[0].replace('<span', '').replace(">", "").replace("style='color:inherit;'", "").strip())
        except: return 0.0
            
    formatted_df['sort_key'] = formatted_df['Strike'].apply(sort_helper); styles_df['sort_key'] = formatted_df['sort_key']
    formatted_df = formatted_df.sort_values('sort_key').drop('sort_key', axis=1).reset_index(drop=True); styles_df = styles_df.sort_values('sort_key').drop('sort_key', axis=1).reset_index(drop=True)

    styled_df = formatted_df.style.apply(lambda x: styles_df, axis=None)
    try: styled_df = styled_df.hide(axis="index")
    except:
        try: styled_df = styled_df.hide_index()
        except: pass
        
    html_table = styled_df.to_html(escape=False)
    replacements = { '<th>CE_Delta</th>': '<th>Delta</th>', '<th>PE_Delta</th>': '<th>Delta</th>', '<th>CE_LTP</th>': '<th>LTP</th>', '<th>PE_LTP</th>': '<th>LTP</th>', '<th>CE_S-REV</th>': '<th>S-REVERSAL</th>', '<th>PE_S-REV</th>': '<th>S-REVERSAL</th>', '<th>CE_VOL</th>': '<th>VOLUME</th>', '<th>PE_VOL</th>': '<th>VOLUME</th>', '<th>CE_OI</th>': '<th>OI</th>', '<th>PE_OI</th>': '<th>OI</th>', '<th>CE_OI_Chg</th>': '<th>OI Chg</th>', '<th>PE_OI_Chg</th>': '<th>OI Chg</th>', '<th>Strike</th>': '<th>ATM ▼ STRIKE</th>' }
    for old, new in replacements.items(): html_table = html_table.replace(old, new)

    spot_line_css = "padding: 0; margin: 0; border-left: 1px solid #c0c0c0; border-right: 1px solid #c0c0c0; background: linear-gradient(to bottom, #ffecb3 0%, #ffecb3 calc(50% - 1.5px), #d32f2f calc(50% - 1.5px), #d32f2f calc(50% + 1.5px), #ffecb3 calc(50% + 1.5px), #ffecb3 100%); height: 38px; text-align: center; vertical-align: middle;"

    spot_html_row = f"""
    <tr style="border: none;">
        <td style="{spot_line_css}"></td><td style="{spot_line_css}"></td><td style="{spot_line_css}"></td>
        <td style="{spot_line_css}">{spot_labels.get('CE_OI', '')}</td><td style="{spot_line_css}">{spot_labels.get('CE_VOL', '')}</td><td style="{spot_line_css}"></td>
        <td style="background-color: white; color: #d32f2f; font-weight: 900; font-size: 13px; border: 2px solid #d32f2f; border-radius: 4px; padding: 4px; text-align: center; white-space: nowrap;">SPOT<br>${live_price:,.2f}</td>
        <td style="{spot_line_css}"></td><td style="{spot_line_css}">{spot_labels.get('PE_VOL', '')}</td><td style="{spot_line_css}">{spot_labels.get('PE_OI', '')}</td>
        <td style="{spot_line_css}"></td><td style="{spot_line_css}"></td><td style="{spot_line_css}"></td>
    </tr>
    """
    html_table = re.sub(r'<tr(?:(?!</tr>).)*?SPOT(?:(?!</tr>).)*?</tr>', spot_html_row, html_table, flags=re.DOTALL)

    full_html = f"""
    <html><head><style>
        body {{ background-color: #f4f6f9; color: black; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; margin: 0; padding: 10px; overflow-x: hidden; }}
        @keyframes blink-green {{ 0% {{ background-color: #00e676; color: black; box-shadow: 0 0 10px #00e676; }} 50% {{ background-color: #00c853; color: white; box-shadow: none; }} 100% {{ background-color: #00e676; color: black; box-shadow: 0 0 10px #00e676; }} }}
        @keyframes blink-red {{ 0% {{ background-color: #ff1744; color: white; box-shadow: 0 0 10px #ff1744; }} 50% {{ background-color: #d50000; color: white; box-shadow: none; }} 100% {{ background-color: #ff1744; color: white; box-shadow: 0 0 10px #ff1744; }} }}
        .top-trend-bar {{ text-align: center; font-weight: 900; padding: 10px; border-radius: 6px; font-size: 16px; margin-bottom: 8px; border: 2px solid transparent; letter-spacing: 1px; text-transform: uppercase; }}
        .trend-bull-run {{ animation: blink-green 1.5s infinite; border-color: #00c853; }}
        .trend-slight-bullish {{ background-color: #c8e6c9; color: #1b5e20; border-color: #81c784; }}
        .trend-blood-bath {{ animation: blink-red 1.5s infinite; border-color: #d50000; }}
        .trend-slight-bearish {{ background-color: #ffcdd2; color: #b71c1c; border-color: #e57373; }}
        .trend-neutral {{ background-color: #e0e0e0; color: #424242; border-color: #bdbdbd; }}
        .stats-container {{ display: flex; width: 100%; font-size: 12px; margin-bottom: 10px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); border-radius: 4px; overflow: hidden; }}
        .stats-red {{ flex: 1; background-color: #e53935; color: white; padding: 8px; text-align: center; border-right: 2px solid white; line-height: 1.6; }}
        .stats-red span {{ font-weight: bold; background-color: rgba(0,0,0,0.2); padding: 2px 6px; border-radius: 4px; }}
        .stats-green {{ flex: 1; background-color: #43a047; color: white; padding: 8px; text-align: center; line-height: 1.6; }}
        .stats-green span {{ font-weight: bold; background-color: rgba(0,0,0,0.2); padding: 2px 6px; border-radius: 4px; }}
        .sr-container {{ display: flex; justify-content: space-between; margin-bottom: 8px; position: relative; }}
        .call-side-label, .put-side-label {{ color: white; border-radius: 5px; padding: 10px; font-weight: bold; text-align: center; position: absolute; top: 0; box-shadow: 0 2px 4px rgba(0,0,0,0.2); }}
        .call-side-label {{ background-color: #81c784; left: 0; }}
        .put-side-label {{ background-color: #e53935; right: 0; }}
        .sr-box {{ background-color: #ffffff; border: 2px solid #81c784; padding: 6px 15px; border-radius: 4px; text-align: center; color: #2e7d32; font-weight: bold; line-height: 1.2; font-size: 11px; margin: 0 auto; min-width: 200px; box-shadow: inset 0px -10px 15px -10px #81c784; text-transform: uppercase; }}
        .sr-box-put {{ border: 2px solid #e53935; color: #d32f2f; box-shadow: inset 0px -10px 15px -10px #e53935; text-transform: uppercase; }}
        .table-wrapper {{ width: 100%; overflow-x: auto; background-color: white; border-radius: 5px; box-shadow: 0 4px 8px rgba(0,0,0,0.1); }}
        table {{ width: max-content; min-width: 100%; border-collapse: collapse; border-spacing: 0; font-size: 12px; }}
        th {{ background-color: #f5f5f5; color: black; text-align: center !important; padding: 8px 6px; border: 1px solid #b0b0b0; font-weight: 900; white-space: nowrap; min-width: 60px; }}
        td {{ text-align: center; padding: 4px 6px; border: 1px solid #c0c0c0; white-space: nowrap; min-width: 60px; color: black; height: 35px; }}
    </style></head>
    <body>
        <div class="top-trend-bar {trend_class}">{trend_text}</div>
        <div class="sr-container">
            <div class="call-side-label">CALL<br>SIDE</div>
            <div class="sr-box">{res_text}<br>{res_badge_html}</div>
            <div class="sr-box sr-box-put">{sup_text}<br>{sup_badge_html}</div>
            <div class="put-side-label">PUT<br>SIDE</div>
        </div>
        <div class="table-wrapper">{html_table}</div>
    </body></html>
    """
    return full_html, raw_reversals

def fetch_tickers_sync_task():
    url_india = "https://api.india.delta.exchange/v2/tickers"
    url_global = "https://api.delta.exchange/v2/tickers"
    headers = {"Accept": "application/json"}
    try:
        resp = requests.get(url_india, headers=headers, timeout=15)
        if resp.status_code == 200:
            res = resp.json()
            if res.get("success"): return res.get("result", []), None
        else: return [], f"India Server Blocked (Error {resp.status_code})"
    except Exception as e: india_err = str(e)[:50]
        
    try:
        resp2 = requests.get(url_global, headers=headers, timeout=15)
        if resp2.status_code == 200:
            res2 = resp2.json()
            if res2.get("success"): return res2.get("result", []), None
        else: return [], f"Global Server Blocked (Error {resp2.status_code})"
    except Exception as e: return [], f"Fetch Error: {str(e)[:50]}"
        
    return [], india_err

def process_coin_options(selected_symbol, all_tickers):
    data = []
    live_price = 0

    for item in all_tickers:
        sym = item.get("symbol", "")
        if sym in [f"{selected_symbol}USD", f"{selected_symbol}USDT", f"{selected_symbol}USDTPERP"]:
            live_price = safe_float(item.get("mark_price", 0))
            break

    for item in all_tickers:
        sym = item.get("symbol", "")
        if sym.startswith(f"C-{selected_symbol}-") or sym.startswith(f"P-{selected_symbol}-"):
            parts = sym.split('-')
            if len(parts) >= 4:
                opt_type = "CE" if parts[0] == "C" else "PE"
                strike = safe_float(parts[2])
                expiry = parts[3]
                greeks = item.get("greeks", {})
                if not isinstance(greeks, dict): greeks = {}
                raw_vol = safe_float(item.get("volume", 0))
                raw_oi = safe_float(item.get("oi", item.get("open_interest", 0)))
                data.append({
                    "Symbol": sym, 
                    "Expiry": expiry, "Type": opt_type, "Strike": strike,
                    "LTP": safe_float(item.get("mark_price", 0)),
                    "Volume": raw_vol * live_price, "OI": raw_oi * live_price,
                    "Delta": safe_float(item.get("delta", greeks.get("delta", 0))),
                    "IV": safe_float(item.get("annualized_iv", 0)) 
                })

    df_raw = pd.DataFrame(data) if data else pd.DataFrame()
    current_log_data = {"Scenario": "NA", "ce_base": "NA", "ce_state": "NA", "ce_target": "NA", "pe_base": "NA", "pe_state": "NA", "pe_target": "NA"}
    new_logs_array = []
    result = {"expiries": [], "html_data": {}, "reversals_data": {}, "history": HISTORY_LOGS.get(selected_symbol, []), "log_data": current_log_data, "new_logs": new_logs_array, "chain_data": {}}
    
    if df_raw.empty: return result

    def parse_date(date_str):
        try: return datetime.strptime(date_str, "%d%m%y")
        except: return datetime.max

    expiries_list = sorted(df_raw["Expiry"].unique().tolist(), key=parse_date)
    result["expiries"] = expiries_list
    for idx, expiry in enumerate(expiries_list[:4]):
        is_main_expiry = (idx == 0)
        html_str, rev_data = generate_html_for_expiry(df_raw, live_price, selected_symbol, expiry, new_logs_array, is_main_expiry)
        result["html_data"][expiry] = html_str
        result["reversals_data"][expiry] = rev_data
        
        exp_df = df_raw[df_raw["Expiry"] == expiry]
        chain_list = []
        for strike in sorted(exp_df["Strike"].unique()):
            ce_row = exp_df[(exp_df["Strike"] == strike) & (exp_df["Type"] == "CE")]
            pe_row = exp_df[(exp_df["Strike"] == strike) & (exp_df["Type"] == "PE")]
            chain_list.append({
                "strike": strike,
                "ce_symbol": str(ce_row["Symbol"].values[0]) if not ce_row.empty else None,
                "ce_delta": float(ce_row["Delta"].values[0]) if not ce_row.empty else 0.0,
                "ce_ltp": float(ce_row["LTP"].values[0]) if not ce_row.empty else 0.0,
                "pe_symbol": str(pe_row["Symbol"].values[0]) if not pe_row.empty else None,
                "pe_delta": float(pe_row["Delta"].values[0]) if not pe_row.empty else 0.0,
                "pe_ltp": float(pe_row["LTP"].values[0]) if not pe_row.empty else 0.0,
            })
        result["chain_data"][expiry] = chain_list
    return result

async def option_chain_worker(mem, log_callback):
    await log_callback("BSM Option Chain Scanner Started 🟢", type_icon="🌐", color="#10b981")
    while True:
        try:
            all_tickers, err = await asyncio.to_thread(fetch_tickers_sync_task)
            if all_tickers and len(all_tickers) > 0:
                for coin in ["BTC", "ETH", "XAUT"]:
                    coin_data = await asyncio.to_thread(process_coin_options, coin, all_tickers)
                    async with mem.lock: 
                        mem.option_chain_data[coin] = coin_data
                        
                        if coin_data and "reversals_data" in coin_data:
                            for expiry, rev_data in coin_data["reversals_data"].items():
                                if rev_data and "Scenario" in rev_data:  
                                    mem.current_market_scenario[f"{coin}USD"] = rev_data["Scenario"]
                                    break
        except Exception:
            pass
        await asyncio.sleep(5)
