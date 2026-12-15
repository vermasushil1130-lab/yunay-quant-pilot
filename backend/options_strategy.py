import time

def get_scenario_based_signals(reversals_data):
    """
    LTP Calculator (COA 1.0) ke Risky, Moderate, Max Pain aur Max Gain 
    levels ke hisaab se Advanced Multi-Target aur Partial Booking signals generate karta hai.
    """
    if not reversals_data:
        return []

    scenario = int(reversals_data.get("Scenario", 0))

    # Resistance Values (Top - Bearish / PE Trades)
    r_risky = float(reversals_data.get("R_Risk_Val", 0))
    r_mod = float(reversals_data.get("R_Mod_Val", 0))
    r_mp = float(reversals_data.get("R_MP_Val", 0))
    r_mg = float(reversals_data.get("R_MG_Val", 0))

    # Support Values (Bottom - Bullish / CE Trades)
    s_risky = float(reversals_data.get("S_Risk_Val", 0))
    s_mod = float(reversals_data.get("S_Mod_Val", 0))
    s_mp = float(reversals_data.get("S_MP_Val", 0))
    s_mg = float(reversals_data.get("S_MG_Val", 0))

    signals = []

    # Helper function to calculate mid-point and targets
    def build_trade_signal(s_key, strat_name, side, entry_price, sl_price, max_gain_price, multiplier):
        targets = {}
        if entry_price > 0 and max_gain_price > 0:
            if side == "buy":
                # Market UP ja raha hai, toh target upar hoga
                mid_target = round((entry_price + max_gain_price) / 2.0, 2)
            else:
                # Market DOWN ja raha hai, toh target neeche hoga
                mid_target = round((entry_price + max_gain_price) / 2.0, 2)
            
            targets[1] = mid_target      # Target 1: Mid-point (Book 50% & SL to Entry)
            targets[2] = max_gain_price  # Target 2: Max Gain

        return {
            "s_key": s_key,
            "strategy_name": strat_name,
            "side": side,
            "raw_entry": entry_price,
            "raw_sl": sl_price,  
            "targets": targets,
            "qty_multiplier": multiplier
        }

    # ==========================================
    # 🟢 1. BULLISH SCENARIOS (3, 5, 7) - BUY CE
    # ==========================================
    if scenario in [3, 5, 7]:
        strat_label = "BULL RUN" if scenario == 7 else "SLIGHT BULLISH"
        
        if s_risky > 0 and s_mp > 0:
            signals.append(build_trade_signal(
                f"SCENARIO_{scenario}", f"{strat_label} (Risky Lot 1)", "buy", s_risky, s_mp, s_mg, 1
            ))
        if s_mod > 0 and s_mp > 0:
            signals.append(build_trade_signal(
                f"SCENARIO_{scenario}", f"{strat_label} (Moderate Lot 2)", "buy", s_mod, s_mp, s_mg, 2
            ))

    # ==========================================
    # 🔴 2. BEARISH SCENARIOS (2, 4, 6) - BUY PE
    # ==========================================
    elif scenario in [2, 4, 6]:
        strat_label = "BLOOD BATH" if scenario == 6 else "SLIGHT BEARISH"
        
        if r_risky > 0 and r_mp > 0:
            signals.append(build_trade_signal(
                f"SCENARIO_{scenario}", f"{strat_label} (Risky Lot 1)", "sell", r_risky, r_mp, r_mg, 1
            ))
        if r_mod > 0 and r_mp > 0:
            signals.append(build_trade_signal(
                f"SCENARIO_{scenario}", f"{strat_label} (Moderate Lot 2)", "sell", r_mod, r_mp, r_mg, 2
            ))

    # ==========================================
    # 🟡 3. NEUTRAL SCENARIO (1)
    # ==========================================
    elif scenario == 1:
        if s_risky > 0 and s_mp > 0:
            signals.append(build_trade_signal(
                "SCENARIO_1", "NATURAL SUPPORT (Risky Lot 1)", "buy", s_risky, s_mp, s_mg, 1
            ))
        if s_mod > 0 and s_mp > 0:
            signals.append(build_trade_signal(
                "SCENARIO_1", "NATURAL SUPPORT (Moderate Lot 2)", "buy", s_mod, s_mp, s_mg, 2
            ))
        if r_risky > 0 and r_mp > 0:
            signals.append(build_trade_signal(
                "SCENARIO_1", "NATURAL RESISTANCE (Risky Lot 1)", "sell", r_risky, r_mp, r_mg, 1
            ))
        if r_mod > 0 and r_mp > 0:
            signals.append(build_trade_signal(
                "SCENARIO_1", "NATURAL RESISTANCE (Moderate Lot 2)", "sell", r_mod, r_mp, r_mg, 2
            ))

    # ==========================================
    # ⚠️ 4. NO TRADE / BOTH SIDE RISKY SCENARIOS (8, 9)
    # ==========================================
    elif scenario in [8, 9]:
        # Engine baaki logic (Both Side Risky) khud option_trade_engine mein handle karega
        pass 

    return signals
