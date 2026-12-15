// App0.jsx
import React, { useState, useEffect, useRef } from 'react';
import { toast } from 'react-toastify';
import { initializeApp } from "firebase/app";
import { getMessaging, getToken, onMessage } from "firebase/messaging";
import { ToggleSwitch } from './App1';

// 🔥 FIREBASE SETUP 🔥
export const firebaseConfig = {
  apiKey: "AIzaSyAqHwBK9Wkxtrh7lcCj_jUE42lxro4x1yU",
  projectId: "dazzling-kite-334907",
  messagingSenderId: "269378700883",
  appId: "1:269378700883:android:3f54a5773c4fa9b8d468a6" // Aapka update kiya hua ID
};

export let messaging;
try {
  const app = initializeApp(firebaseConfig);
  messaging = getMessaging(app);
} catch (err) {
  console.log("Firebase Init Error:", err);
}

export { getToken, onMessage };

export const getAuthHeaders = (isAdmin = false) => {
  const token = localStorage.getItem("quantum_token") || "";
  const headers = { 
    'Content-Type': 'application/json',
    'X-Auth-Token': token 
  };
  if (isAdmin) {
    headers['X-Admin-Token'] = token;
  }
  return headers;
};

export const SymbolPriceTicker = ({ price }) => {
  const prevPriceRef = useRef(price);
  const [textColor, setTextColor] = useState('#10b981');

  useEffect(() => {
    if (price > prevPriceRef.current && prevPriceRef.current !== 0) {
      setTextColor('#10b981'); 
    } else if (price < prevPriceRef.current && prevPriceRef.current !== 0) {
      setTextColor('#ef4444'); 
    }
    prevPriceRef.current = price;
  }, [price]);

  return (
    <span style={{ fontSize: '18px', fontWeight: '900', color: textColor, transition: 'color 0.2s ease-out' }}>
      ${Number(price || 0).toFixed(2)}
    </span>
  );
};

export const AuthScreen = ({ theme, authMode, setAuthMode, authForm, setAuthForm, handleAuth, authMsg }) => {
  return (
    <div className={`theme-${theme}`} style={{ backgroundColor: 'var(--bg-main)', color: 'var(--text-main)', minHeight: '100vh', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center' }}>
      <div style={{ backgroundColor: 'var(--bg-card)', border: '2px solid var(--border-main)', padding: '30px', borderRadius: '10px', width: '380px', textAlign: 'center' }}>
        <h2 className="blinking-title" style={{ margin: '0 0 20px 0' }}>⚡ YUNAY CRYPTO AI AGENT</h2>
        <div style={{ display: 'flex', gap: '10px', marginBottom: '20px' }}>
          <button onClick={() => setAuthMode('login')} style={{ flex: 1, padding: '12px', background: authMode === 'login' ? 'var(--border-main)' : 'var(--bg-button)', color: 'var(--text-white)', border: '1px solid var(--border-main)', cursor: 'pointer' }}>LOGIN</button>
          <button onClick={() => setAuthMode('register')} style={{ flex: 1, padding: '12px', background: authMode === 'register' ? 'var(--border-main)' : 'var(--bg-button)', color: 'var(--text-white)', border: '1px solid var(--border-main)', cursor: 'pointer' }}>SIGN UP</button>
        </div>
        <form onSubmit={handleAuth} style={{ display: 'flex', flexDirection: 'column', gap: '15px' }}>
          <input placeholder="Username" value={authForm.username} onChange={e => setAuthForm({...authForm, username: e.target.value})} style={{ padding: '12px', background: 'var(--bg-input)', color: 'var(--text-white)', border: '1px solid var(--border-main)', borderRadius: '6px', fontSize: '16px' }} required />
          <input type="password" placeholder="Password" value={authForm.password} onChange={e => setAuthForm({...authForm, password: e.target.value})} style={{ padding: '12px', background: 'var(--bg-input)', color: 'var(--text-white)', border: '1px solid var(--border-main)', borderRadius: '6px', fontSize: '16px' }} required />
          <button type="submit" style={{ padding: '12px', background: '#10b981', color: 'black', border: 'none', borderRadius: '6px', cursor: 'pointer', fontWeight: '900', fontSize: '16px' }}>{authMode === 'login' ? 'LOGIN' : 'START TRIAL'}</button>
        </form>
        {authMsg && <div style={{ marginTop: '15px', color: (authMsg || "").includes('✅') ? '#10b981' : '#ef4444', fontSize: '14px', fontWeight: 'bold' }}>{authMsg}</div>}
      </div>
    </div>
  );
};

export const Backtest = ({ baseUrl }) => {
  // 🔥 FIX: UI DROPDOWN LIST UPDATED 🔥
    const STRATEGIES = [
    "BS-BUY",                 // 🔥 Yeh wapas aa gaye
    "BS-SELL",                // 🔥 Yeh wapas aa gaye
    "1. Natural (Neutral)",
    "2. Slight Bearish",
    "3. Slight Bullish",
    "4. Bull Run",
    "5. Blood Bath",
    "6. Both Side Risky",
    "2-STAR BUY",
    "2-STAR SELL",
    "5-STAR LONG",
    "5-STAR SHORT",
    "5-STAR BUY BREAKOUT",
    "5-STAR SELL BREAKOUT",
    "TEST D1 CALL",
    "TEST D1 PUT",
    "OPTION SELLING CE",
    "OPTION SELLING PE"
  ];


  const [selectedStrategy, setSelectedStrategy] = useState(STRATEGIES[0]);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [botRunning, setBotRunning] = useState(false);

  useEffect(() => {
    fetch(`${baseUrl}/backtest-bot-status`)
      .then(res => res.json())
      .then(resData => { if (resData.success) setBotRunning(resData.is_running); })
      .catch(e => console.error(e));
      
    fetchBacktestData();
  }, [selectedStrategy]);

  const fetchBacktestData = async () => {
    setLoading(true);
    try {
      const res = await fetch(`${baseUrl}/backtest-data?strategy=${selectedStrategy}`);
      const resData = await res.json();
      if (resData.success) setData(resData);
      else setData(null);
    } catch (error) { console.error("Error:", error); }
    setLoading(false);
  };

  const toggleGhostBot = async () => {
    try {
      const res = await fetch(`${baseUrl}/toggle-backtest-bot`, { method: 'POST' });
      const resData = await res.json();
      if (resData.success) {
        setBotRunning(resData.is_running);
        toast.success(resData.is_running ? "🤖 Backtest Bot Started Background Tracking!" : "🛑 Backtest Bot Stopped!");
      }
    } catch (error) { toast.error("Error toggling bot!"); }
  };

  return (
    <div style={{ backgroundColor: 'var(--bg-card)', border: '2px solid var(--border-main)', padding: '20px', borderRadius: '8px', paddingBottom: '80px' }}>
      
      <div style={{ backgroundColor: 'var(--bg-main)', border: '1px solid var(--border-main)', padding: '15px', borderRadius: '8px', marginBottom: '20px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
        <div>
          <h3 style={{ margin: 0, color: 'var(--text-white)' }}>🤖 Ghost Bot Status: 
            <span style={{ color: botRunning ? '#10b981' : '#ef4444', marginLeft: '10px' }}>
              {botRunning ? '🟢 RUNNING' : '🔴 STOPPED'}
            </span>
          </h3>
          <p style={{ margin: '5px 0 0 0', fontSize: '12px', color: 'var(--text-main)' }}>Bot auto-trades in background (Auto-Risk Mode) to collect accurate forward-test data.</p>
        </div>
        <button 
          onClick={toggleGhostBot}
          style={{ padding: '12px 20px', background: botRunning ? 'transparent' : '#10b981', color: botRunning ? '#ef4444' : 'black', border: `2px solid ${botRunning ? '#ef4444' : '#10b981'}`, borderRadius: '6px', fontWeight: 'bold', cursor: 'pointer', fontSize: '15px' }}
        >
          {botRunning ? '🛑 STOP GHOST BOT' : '🚀 START GHOST BOT'}
        </button>
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px dashed var(--border-main)', paddingBottom: '12px', marginBottom: '20px', flexWrap: 'wrap', gap: '10px' }}>
        <h2 style={{ color: 'var(--text-title)', margin: 0 }}>
          🧪 LIVE FORWARD-TESTING RESULTS
        </h2>
        <div style={{ display: 'flex', gap: '10px', alignItems: 'center' }}>
          <select 
            value={selectedStrategy} 
            onChange={(e) => setSelectedStrategy(e.target.value)}
            style={{ padding: '10px', background: 'var(--bg-input)', color: 'white', border: '1px solid var(--border-main)', borderRadius: '6px', fontWeight: 'bold', fontSize: '15px', outline: 'none', cursor: 'pointer' }}
          >
            {STRATEGIES.map((strat, index) => (
              <option key={index} value={strat}>{strat}</option>
            ))}
          </select>
        </div>
      </div>

      <div style={{ display: 'flex', gap: '15px', marginBottom: '20px', flexWrap: 'wrap' }}>
         <div style={{ flex: 1, minWidth: '150px', padding: '15px', backgroundColor: 'var(--bg-input)', borderRadius: '8px', textAlign: 'center', border: '1px solid var(--border-main)' }}>
            <div style={{ color: 'var(--text-main)', fontSize: '14px', fontWeight: 'bold' }}>Total Trades</div>
            <div style={{ fontSize: '32px', fontWeight: 'bold', color: '#38bdf8' }}>{data?.total_trades || 0}</div>
         </div>
         <div style={{ flex: 1, minWidth: '150px', padding: '15px', backgroundColor: 'var(--bg-input)', borderRadius: '8px', textAlign: 'center', border: '1px solid var(--border-main)' }}>
            <div style={{ color: 'var(--text-main)', fontSize: '14px', fontWeight: 'bold' }}>Win Rate</div>
            <div style={{ fontSize: '32px', fontWeight: 'bold', color: '#10b981' }}>{data?.win_rate || 0}%</div>
         </div>
         <div style={{ flex: 1, minWidth: '150px', padding: '15px', backgroundColor: 'var(--bg-input)', borderRadius: '8px', textAlign: 'center', border: '1px solid var(--border-main)' }}>
            <div style={{ color: 'var(--text-main)', fontSize: '14px', fontWeight: 'bold' }}>Total Net Profit</div>
            <div style={{ fontSize: '32px', fontWeight: 'bold', color: (data?.total_profit >= 0) ? '#10b981' : '#ef4444' }}>
               ${data?.total_profit || 0}
            </div>
         </div>
      </div>

      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '14px', minWidth: '700px' }}>
           <thead>
             <tr style={{ color: '#38bdf8', borderBottom: '1px solid var(--border-main)' }}>
               <th style={{ padding: '12px 10px' }}>TIMESTAMP</th>
               <th style={{ padding: '12px 10px' }}>SYMBOL</th>
               <th style={{ padding: '12px 10px' }}>SIDE</th>
               <th style={{ padding: '12px 10px' }}>QTY</th>
               <th style={{ padding: '12px 10px' }}>ENTRY</th>
               <th style={{ padding: '12px 10px' }}>EXIT</th>
               <th style={{ padding: '12px 10px' }}>PnL</th>
             </tr>
           </thead>
           <tbody>
             {loading ? (
               <tr><td colSpan="7" style={{ padding: '24px', textAlign: 'center', color: 'var(--text-main)' }}>⏳ Fetching Backtest Data...</td></tr>
             ) : data?.history?.length > 0 ? (
               data.history.map((t, i) => (
                 <tr key={i} style={{ borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
                   <td style={{ padding: '12px 10px', color: 'var(--text-white)' }}>{t.timestamp}</td>
                   <td style={{ padding: '12px 10px', color: '#10b981', fontWeight: 'bold' }}>{t.symbol}</td>
                   <td style={{ padding: '12px 10px', color: t.side.toLowerCase() === 'buy' ? '#10b981' : '#ef4444', fontWeight: 'bold' }}>{t.side.toUpperCase()}</td>
                   <td style={{ padding: '12px 10px', color: '#f59e0b', fontWeight: 'bold' }}>{t.qty || '-'}</td>
                   <td style={{ padding: '12px 10px', color: 'var(--text-white)' }}>${Number(t.entry_price).toFixed(2)}</td>
                   <td style={{ padding: '12px 10px', color: 'var(--text-white)' }}>${Number(t.exit_price).toFixed(2)}</td>
                   <td style={{ padding: '12px 10px', color: t.pnl >= 0 ? '#10b981' : '#ef4444', fontWeight: 'bold' }}>${t.pnl >= 0 ? '+' : ''}{Number(t.pnl).toFixed(2)}</td>
                 </tr>
               ))
             ) : (
               <tr><td colSpan="7" style={{ padding: '24px', textAlign: 'center', color: 'var(--text-main)' }}>⚠️ No trades found for this strategy yet. 'START GHOST BOT' pe click karein.</td></tr>
             )}
           </tbody>
        </table>
      </div>
    </div>
  );
};

export const AnalyticsPanel = ({ currentUser, analyticsData, API_URL, getAuthHeaders, fetchAnalytics, fetchData }) => {
  return (
    <div style={{ backgroundColor: 'var(--bg-card)', border: '2px solid var(--border-main)', padding: '20px', borderRadius: '8px' }}>
      
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px dashed var(--border-main)', paddingBottom: '12px', marginBottom: '20px', flexWrap: 'wrap', gap: '10px' }}>
        <h2 style={{ color: 'var(--text-title)', margin: 0 }}>
          📈 TRADE ANALYTICS & HISTORY
        </h2>
        <button 
          onClick={() => {
            if (window.confirm("Kya aap apni saari trade history delete karna chahte hain?")) {
              fetch(`${API_URL}/analytics/clear/${currentUser}`, { method: 'DELETE', headers: getAuthHeaders() })
                .then(res => res.json())
                .then(resData => {
                  if (resData.success) {
                    toast.success("🗑️ History cleared successfully!");
                    fetchAnalytics(); 
                    fetchData(); 
                  } else {
                    toast.error("Failed to clear history");
                  }
                });
            }
          }}
          style={{
            background: '#ef4444', color: 'white', border: 'none', 
            padding: '10px 15px', borderRadius: '6px', cursor: 'pointer', fontWeight: 'bold', fontSize: '14px'
          }}
        >
          🗑️ CLEAR HISTORY
        </button>
      </div>
      
      <div style={{ display: 'flex', gap: '15px', marginBottom: '20px', flexWrap: 'wrap' }}>
         <div style={{ flex: 1, minWidth: '150px', padding: '15px', backgroundColor: 'var(--bg-input)', borderRadius: '8px', textAlign: 'center', border: '1px solid var(--border-main)' }}>
            <div style={{ color: 'var(--text-main)', fontSize: '14px', fontWeight: 'bold' }}>Total Trades</div>
            <div style={{ fontSize: '32px', fontWeight: 'bold', color: '#38bdf8' }}>{analyticsData.length}</div>
         </div>
         <div style={{ flex: 1, minWidth: '150px', padding: '15px', backgroundColor: 'var(--bg-input)', borderRadius: '8px', textAlign: 'center', border: '1px solid var(--border-main)' }}>
            <div style={{ color: 'var(--text-main)', fontSize: '14px', fontWeight: 'bold' }}>Win Rate</div>
            <div style={{ fontSize: '32px', fontWeight: 'bold', color: '#10b981' }}>
               {analyticsData.length > 0 ? ((analyticsData.filter(t => t.realized_pnl > 0).length / analyticsData.length) * 100).toFixed(1) : 0}%
            </div>
         </div>
         <div style={{ flex: 1, minWidth: '150px', padding: '15px', backgroundColor: 'var(--bg-input)', borderRadius: '8px', textAlign: 'center', border: '1px solid var(--border-main)' }}>
            <div style={{ color: 'var(--text-main)', fontSize: '14px', fontWeight: 'bold' }}>Total Net Profit</div>
            <div style={{ fontSize: '32px', fontWeight: 'bold', color: analyticsData.reduce((a,b)=>a+b.realized_pnl,0) >= 0 ? '#10b981' : '#ef4444' }}>
               ${analyticsData.reduce((a,b)=>a+b.realized_pnl,0).toFixed(2)}
            </div>
         </div>
      </div>

      {analyticsData.length > 0 && (
          <div style={{ width: '100%', backgroundColor: 'var(--bg-input)', height: '16px', borderRadius: '8px', overflow: 'hidden', display: 'flex', marginBottom: '24px', border: '1px solid var(--border-main)' }}>
             <div style={{ flex: analyticsData.filter(t => t.realized_pnl > 0).length, backgroundColor: '#10b981', transition: 'all 0.3s' }}></div>
             <div style={{ flex: analyticsData.filter(t => t.realized_pnl <= 0).length, backgroundColor: '#ef4444', transition: 'all 0.3s' }}></div>
          </div>
      )}

      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '14px', minWidth: '700px' }}>
           <thead>
             <tr style={{ color: '#38bdf8', borderBottom: '1px solid var(--border-main)' }}>
               <th style={{ padding: '12px 10px' }}>TIMESTAMP</th>
               <th style={{ padding: '12px 10px' }}>MODE</th>
               <th style={{ padding: '12px 10px' }}>SYMBOL</th>
               <th style={{ padding: '12px 10px' }}>STRATEGY</th>
               <th style={{ padding: '12px 10px' }}>SIDE</th>
               <th style={{ padding: '12px 10px' }}>QTY</th>
               <th style={{ padding: '12px 10px' }}>PnL</th>
             </tr>
           </thead>
           <tbody>
             {analyticsData.length > 0 ? analyticsData.map(t => (
               <tr key={t.id} style={{ borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
                 <td style={{ padding: '12px 10px', color: 'var(--text-white)' }}>{t.timestamp}</td>
                 <td style={{ padding: '12px 10px' }}>
                    {t.is_paper ? <span style={{color: '#f59e0b', fontWeight: 'bold'}}>🧪 Paper</span> : <span style={{color: '#3b82f6', fontWeight: 'bold'}}>⚡ Live</span>}
                 </td>
                 <td style={{ padding: '12px 10px', color: '#10b981', fontWeight: 'bold' }}>{t.symbol}</td>
                 <td style={{ padding: '12px 10px', color: 'var(--text-white)' }}>{t.strategy}</td>
                 <td style={{ padding: '12px 10px', color: t.side.toLowerCase() === 'buy' ? '#10b981' : '#ef4444', fontWeight: 'bold' }}>{t.side.toUpperCase()}</td>
                 <td style={{ padding: '12px 10px', color: '#f59e0b', fontWeight: 'bold' }}>{t.qty || '-'}</td>
                 <td style={{ padding: '12px 10px', color: t.realized_pnl >= 0 ? '#10b981' : '#ef4444', fontWeight: 'bold' }}>${t.realized_pnl.toFixed(2)}</td>
               </tr>
             )) : <tr><td colSpan="7" style={{ padding: '24px', textAlign: 'center', color: 'var(--text-main)' }}>⏳ No trade history found...</td></tr>}
           </tbody>
        </table>
      </div>
    </div>
  );
};

export const SettingsPanel = ({ configForm, setConfigForm, showKeys, setShowKeys, isKeySaved, toggleBrowserNotifications, saveConfig }) => {
  return (
    <div style={{ backgroundColor: 'var(--bg-card)', border: '2px solid var(--border-main)', padding: '20px', borderRadius: '8px' }}>
      <div style={{ color: 'var(--text-title)', fontSize: '18px', marginBottom: '16px', fontWeight: 'bold' }}>🛡️ RMS CONTROLLER (API KEYS & RISK)</div>
      
      <div style={{ marginBottom: '20px', paddingBottom: '16px', borderBottom: '1px dashed var(--border-main)' }}>
        
        {/* 🔥 BROWSER PUSH NOTIFICATIONS UI 🔥 */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '16px', padding: '14px', backgroundColor: 'var(--bg-input)', border: '1px solid #10b981', borderRadius: '8px', marginBottom: '20px' }}>
          <div style={{ display: 'flex', flexDirection: 'column', flex: 1 }}>
            <span style={{ color: '#10b981', fontSize: '16px', fontWeight: 'bold' }}>🔔 BROWSER PUSH NOTIFICATIONS</span>
            <span style={{ color: 'var(--text-main)', fontSize: '12px' }}>Get live trade alerts directly on your phone/browser.</span>
          </div>
          <button onClick={toggleBrowserNotifications} style={{ background: configForm.fcm_token ? 'transparent' : '#10b981', color: configForm.fcm_token ? '#ef4444' : 'black', border: `1px solid ${configForm.fcm_token ? '#ef4444' : '#10b981'}`, padding: '10px 15px', borderRadius: '6px', fontWeight: 'bold', cursor: 'pointer' }}>
            {configForm.fcm_token ? '🔕 DISABLE NOW' : '🔔 ENABLE NOW'}
          </button>
        </div>
        
        <div style={{ display: 'flex', alignItems: 'center', gap: '16px', padding: '14px', backgroundColor: 'var(--bg-input)', border: '1px solid #f59e0b', borderRadius: '8px', marginBottom: '20px' }}>
          <ToggleSwitch checked={configForm.is_paper_trading} onChange={e => setConfigForm({...configForm, is_paper_trading: e.target.checked})} />
          <div style={{ display: 'flex', flexDirection: 'column' }}>
            <span style={{ color: '#f59e0b', fontSize: '16px', fontWeight: 'bold' }}>🧪 ENABLE PAPER TRADING</span>
            <span style={{ color: 'var(--text-main)', fontSize: '12px' }}>Test strategies with virtual money. No API Key required.</span>
          </div>
        </div>

        <div onClick={() => setShowKeys(!showKeys)} style={{ display: 'inline-flex', padding: '8px 14px', background: 'var(--bg-input)', border: '1px solid var(--border-main)', borderRadius: '6px', cursor: 'pointer', marginBottom: '16px', color: 'var(--text-main)', fontSize: '14px', fontWeight: 'bold' }}>
          {showKeys ? '👁️ HIDE API KEYS' : '👁️‍🗨️ SHOW API KEYS'}
        </div>
        
        <div style={{ display: 'flex', gap: '16px', flexWrap: 'wrap' }}>
          <div style={{ flex: 1, minWidth: '220px' }}>
            <div style={{ marginBottom: '6px', fontSize: '15px' }}>API Key</div>
            <input type={showKeys ? 'text' : 'password'} placeholder={isKeySaved ? "•••••••• (Saved Securely)" : "Enter API Key"} value={configForm.api_key} onChange={e => setConfigForm({...configForm, api_key: e.target.value})} style={{ width: '100%', padding: '12px', background: 'var(--bg-input)', color: 'white', border: '1px solid var(--border-main)', borderRadius: '6px', fontSize: '15px' }} />
          </div>
          <div style={{ flex: 1, minWidth: '220px' }}>
            <div style={{ marginBottom: '6px', fontSize: '15px' }}>API Secret</div>
            <input type={showKeys ? 'text' : 'password'} placeholder={isKeySaved ? "•••••••• (Saved Securely)" : "Enter API Secret"} value={configForm.api_secret} onChange={e => setConfigForm({...configForm, api_secret: e.target.value})} style={{ width: '100%', padding: '12px', background: 'var(--bg-input)', color: 'white', border: '1px solid var(--border-main)', borderRadius: '6px', fontSize: '15px' }} />
          </div>
        </div>

        <div style={{ display: 'flex', gap: '16px', flexWrap: 'wrap', marginTop: '16px' }}>
          <div style={{ flex: 1, minWidth: '120px' }}>
            <div style={{ marginBottom: '6px', fontSize: '15px' }}>BTC Futures Qty</div>
            <input type="number" value={configForm.btc_qty} onChange={e => setConfigForm({...configForm, btc_qty: Number(e.target.value)})} style={{ width: '100%', padding: '12px', background: 'var(--bg-input)', color: 'white', border: '1px solid var(--border-main)', borderRadius: '6px', fontSize: '15px' }} />
          </div>
          <div style={{ flex: 1, minWidth: '120px' }}>
            <div style={{ marginBottom: '6px', fontSize: '15px' }}>ETH Futures Qty</div>
            <input type="number" value={configForm.eth_qty} onChange={e => setConfigForm({...configForm, eth_qty: Number(e.target.value)})} style={{ width: '100%', padding: '12px', background: 'var(--bg-input)', color: 'white', border: '1px solid var(--border-main)', borderRadius: '6px', fontSize: '15px' }} />
          </div>
            <div style={{ flex: 1, minWidth: '120px' }}>
            <div style={{ marginBottom: '6px', fontSize: '15px' }}>XAUT Futures Qty</div>
            <input type="number" value={configForm.xaut_qty} onChange={e => setConfigForm({...configForm, xaut_qty: Number(e.target.value)})} style={{ width: '100%', padding: '12px', background: 'var(--bg-input)', color: 'white', border: '1px solid var(--border-main)', borderRadius: '6px', fontSize: '15px' }} />
          </div>
        </div>

        <div style={{ display: 'flex', gap: '16px', flexWrap: 'wrap', marginTop: '16px', borderLeft: '3px solid #3b82f6', paddingLeft: '16px' }}>
          <div style={{ flex: 1, minWidth: '90px' }}>
            <div style={{ marginBottom: '6px', color: '#3b82f6', fontSize: '13px', fontWeight: 'bold' }}>BTC Opt Base</div>
            <input type="number" value={configForm.btc_opt_base_qty} onChange={e => setConfigForm({...configForm, btc_opt_base_qty: Number(e.target.value)})} style={{ width: '100%', padding: '10px', background: 'var(--bg-input)', color: 'white', border: '1px solid #3b82f6', borderRadius: '6px', fontSize: '15px' }} />
          </div>
          <div style={{ flex: 1, minWidth: '90px' }}>
            <div style={{ marginBottom: '6px', color: '#f59e0b', fontSize: '13px', fontWeight: 'bold' }}>BTC Opt Avg</div>
            <input type="number" value={configForm.btc_opt_avg_qty} onChange={e => setConfigForm({...configForm, btc_opt_avg_qty: Number(e.target.value)})} style={{ width: '100%', padding: '10px', background: 'var(--bg-input)', color: 'white', border: '1px solid #f59e0b', borderRadius: '6px', fontSize: '15px' }} />
          </div>
          <div style={{ flex: 1, minWidth: '90px' }}>
            <div style={{ marginBottom: '6px', color: '#3b82f6', fontSize: '13px', fontWeight: 'bold' }}>ETH Opt Base</div>
            <input type="number" value={configForm.eth_opt_base_qty} onChange={e => setConfigForm({...configForm, eth_opt_base_qty: Number(e.target.value)})} style={{ width: '100%', padding: '10px', background: 'var(--bg-input)', color: 'white', border: '1px solid #3b82f6', borderRadius: '6px', fontSize: '15px' }} />
          </div>
          <div style={{ flex: 1, minWidth: '90px' }}>
            <div style={{ marginBottom: '6px', color: '#f59e0b', fontSize: '13px', fontWeight: 'bold' }}>ETH Opt Avg</div>
            <input type="number" value={configForm.eth_opt_avg_qty} onChange={e => setConfigForm({...configForm, eth_opt_avg_qty: Number(e.target.value)})} style={{ width: '100%', padding: '10px', background: 'var(--bg-input)', color: 'white', border: '1px solid #f59e0b', borderRadius: '6px', fontSize: '15px' }} />
          </div>
          <div style={{ flex: 1, minWidth: '90px' }}>
            <div style={{ marginBottom: '6px', color: '#3b82f6', fontSize: '13px', fontWeight: 'bold' }}>XAUT Opt Base</div>
            <input type="number" value={configForm.xaut_opt_base_qty} onChange={e => setConfigForm({...configForm, xaut_opt_base_qty: Number(e.target.value)})} style={{ width: '100%', padding: '10px', background: 'var(--bg-input)', color: 'white', border: '1px solid #3b82f6', borderRadius: '6px', fontSize: '15px' }} />
          </div>
          <div style={{ flex: 1, minWidth: '90px' }}>
            <div style={{ marginBottom: '6px', color: '#f59e0b', fontSize: '13px', fontWeight: 'bold' }}>XAUT Opt Avg</div>
            <input type="number" value={configForm.xaut_opt_avg_qty} onChange={e => setConfigForm({...configForm, xaut_opt_avg_qty: Number(e.target.value)})} style={{ width: '100%', padding: '10px', background: 'var(--bg-input)', color: 'white', border: '1px solid #f59e0b', borderRadius: '6px', fontSize: '15px' }} />
          </div>
        </div>

        <div style={{ display: 'flex', gap: '16px', flexWrap: 'wrap', marginTop: '16px', alignItems: 'center', backgroundColor: 'var(--bg-input)', padding: '14px', borderRadius: '6px', border: '1px solid var(--border-main)' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
            <ToggleSwitch checked={configForm.risk_mode} onChange={e => setConfigForm({...configForm, risk_mode: e.target.checked})} />
            <span style={{ color: 'var(--text-white)', fontSize: '16px' }}>Auto Risk Mode (Calc Qty using Capital)</span>
          </div>
          {configForm.risk_mode && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px', flex: 1 }}>
              <span style={{ color: 'var(--text-white)', fontSize: '15px', whiteSpace: 'nowrap' }}>Risk Capital ($):</span>
              <input type="number" placeholder="1000" value={configForm.risk_value} onChange={e => setConfigForm({...configForm, risk_value: Number(e.target.value)})} style={{ width: '120px', padding: '8px 12px', background: 'var(--bg-main)', color: 'var(--text-white)', border: '1px solid var(--border-main)', borderRadius: '6px', fontSize: '15px' }} />
            </div>
          )}
        </div>

        <div style={{ display: 'flex', gap: '16px', flexWrap: 'wrap', marginTop: '16px' }}>
          <div style={{ flex: 1, minWidth: '220px' }}>
            <div style={{ marginBottom: '6px', fontSize: '15px' }}>Telegram Chat ID (For Mobile Alerts)</div>
            <input type="text" placeholder="e.g. 123456789" value={configForm.telegram_chat_id} onChange={e => setConfigForm({...configForm, telegram_chat_id: e.target.value})} style={{ width: '100%', padding: '12px', background: 'var(--bg-input)', color: 'white', border: '1px solid var(--border-main)', borderRadius: '6px', fontSize: '15px' }} />
          </div>
        </div>

      </div>
      <button onClick={saveConfig} style={{ width: '100%', padding: '14px', background: '#10b981', border: 'none', color: 'black', borderRadius: '6px', cursor: 'pointer', fontWeight: 'bold' }}>💾 SAVE RMS CONFIG</button>
    </div>
  );
};
