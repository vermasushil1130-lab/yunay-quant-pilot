// App1.jsx
import React, { useState, useEffect, useRef } from 'react';
import { createChart, CandlestickSeries } from 'lightweight-charts'; 

export const fmt = (val) => {
    if (!val || isNaN(val)) return val || 'NA';
    return Number(val).toFixed(2);
};

// ==========================================
// 2. UI ELEMENTS
// ==========================================
export const ToggleSwitch = ({ checked, onChange, disabled = false }) => (
  <label style={{ position: 'relative', display: 'inline-block', width: '36px', height: '20px', flexShrink: 0, cursor: disabled ? 'pointer' : 'pointer', opacity: disabled ? 0.6 : 1 }}>
    <input type="checkbox" checked={checked} onChange={onChange} style={{ opacity: 0, width: 0, height: 0, position: 'absolute' }} />
    <span style={{
      position: 'absolute', top: 0, left: 0, right: 0, bottom: 0,
      backgroundColor: checked ? '#3b82f6' : 'var(--bg-button)',
      border: `1px solid ${checked ? '#3b82f6' : 'var(--border-main)'}`,
      borderRadius: '20px', transition: '0.3s', display: 'flex', alignItems: 'center', padding: '0 2px'
    }}>
      <span style={{
        width: '14px', height: '14px', backgroundColor: checked ? '#ffffff' : 'var(--text-main)',
        borderRadius: '50%', transition: '0.3s', transform: checked ? 'translateX(16px)' : 'translateX(0)'
      }} />
    </span>
  </label>
);

export const TerminalClock = () => {
  const [time, setTime] = useState(new Date().toLocaleTimeString('en-IN', { hour12: false }));
  useEffect(() => { 
      const interval = setInterval(() => setTime(new Date().toLocaleTimeString('en-IN', { hour12: false })), 1000); 
      return () => clearInterval(interval); 
  }, []);
  return <span style={{ color: '#10b981', fontFamily: 'monospace' }}>{time}</span>;
};

export const PriceTicker = ({ price }) => {
  const prevPriceRef = useRef(price);
  const [flashClass, setFlashClass] = useState('price-default');
  useEffect(() => {
    if (price === 0) return; 
    if (price > prevPriceRef.current && prevPriceRef.current !== 0) setFlashClass('price-up');
    else if (price < prevPriceRef.current && prevPriceRef.current !== 0) setFlashClass('price-down');
    prevPriceRef.current = price;
    const timer = setTimeout(() => setFlashClass('price-default'), 400); 
    return () => clearTimeout(timer);
  }, [price]);
  return <span className={flashClass} style={{ fontSize: '18px', transition: 'color 0.2s ease-out' }}>${Number(price || 0).toFixed(2)}</span>;
};

export class ErrorBoundary extends React.Component {
  constructor(props) { super(props); this.state = { hasError: false, errorMsg: "" }; }
  static getDerivedStateFromError(error) { return { hasError: true, errorMsg: error.toString() }; }
  componentDidCatch(error, errorInfo) { console.error("Crash Prevented:", error, errorInfo); }
  render() {
    if (this.state.hasError) {
      return (
        <div style={{ backgroundColor: '#060913', color: '#ef4444', height: '100vh', padding: '20px', fontFamily: 'monospace', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center' }}>
          <h2>🚨 UI Render Crash Prevented!</h2>
          <p style={{color: 'white', marginTop: '10px'}}>{this.state.errorMsg}</p>
          <button onClick={() => window.location.reload()} style={{ marginTop: '20px', padding: '12px 24px', background: '#10b981', color: 'black', cursor: 'pointer', border: 'none', borderRadius: '4px' }}>RELOAD SYSTEM</button>
        </div>
      );
    }
    return this.props.children;
  }
}

// ==========================================
// 3. MODALS AND CHARTS
// ==========================================
export const UpgradeModal = ({ isOpen, onClose }) => {
    if (!isOpen) return null;

    const handlePay = (amount, planName) => {
        const upiId = "verma5606-3@oksbi";
        const url = `upi://pay?pa=${upiId}&pn=YunayAlgo&am=${amount}&cu=INR&tn=Upgrade to ${planName}`;
        window.location.href = url; 
    };

    const requestCommission = () => {
        alert("To activate the 20% Profit Sharing Plan, please contact Admin/Owner directly via WhatsApp or Telegram.");
    };

    return (
        <div style={{ position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: 'rgba(0,0,0,0.85)', display: 'flex', justifyContent: 'center', alignItems: 'center', zIndex: 10000, padding: '20px' }}>
            <div style={{ backgroundColor: 'var(--bg-card)', border: '2px solid #3b82f6', borderRadius: '8px', padding: '25px', width: '100%', maxWidth: '500px', textAlign: 'center', boxShadow: '0 0 20px rgba(59, 130, 246, 0.4)', maxHeight: '90vh', overflowY: 'auto' }}>
                <h2 style={{ color: '#38bdf8', marginTop: 0 }}>🚀 UPGRADE YOUR PLAN</h2>
                <p style={{ color: 'var(--text-main)', fontSize: '13px', marginBottom: '20px' }}>Unlock premium algorithmic strategies and market scenarios to maximize your trading potential.</p>

                <div style={{ display: 'flex', gap: '15px', flexDirection: 'column' }}>
                    <div style={{ border: '1px solid #10b981', borderRadius: '6px', padding: '15px', backgroundColor: 'rgba(16, 185, 129, 0.05)' }}>
                        <h3 style={{ color: '#10b981', margin: '0 0 10px 0' }}>PRO PLAN - ₹999/Month</h3>
                        <ul style={{ color: 'var(--text-white)', fontSize: '12px', textAlign: 'left', margin: '0 0 15px 0', paddingLeft: '20px' }}>
                            <li>Unlock All Main Strategies (2-Star, 5-Star Breakouts)</li>
                            <li>Automated Trailing Stop Loss & Target Bookings</li>
                        </ul>
                        <button onClick={() => handlePay(999, 'PRO')} style={{ width: '100%', padding: '10px', backgroundColor: '#10b981', color: 'black', fontWeight: 'bold', border: 'none', borderRadius: '4px', cursor: 'pointer' }}>PAY VIA GOOGLE PAY (₹999)</button>
                    </div>

                    <div style={{ border: '1px solid #ef4444', borderRadius: '6px', padding: '15px', backgroundColor: 'rgba(239, 68, 68, 0.05)' }}>
                        <h3 style={{ color: '#ef4444', margin: '0 0 10px 0' }}>ADVANCED / VIP PLAN - ₹2499/Month</h3>
                        <ul style={{ color: 'var(--text-white)', fontSize: '12px', textAlign: 'left', margin: '0 0 15px 0', paddingLeft: '20px' }}>
                            <li>Everything in PRO Plan included</li>
                            <li>Unlock 9 Market Scenarios (Bull/Bear Runs, Blood Bath)</li>
                            <li>Unlock Magical D-Line Options Auto-Trade</li>
                        </ul>
                        <button onClick={() => handlePay(2499, 'ADVANCED')} style={{ width: '100%', padding: '10px', backgroundColor: '#ef4444', color: 'white', fontWeight: 'bold', border: 'none', borderRadius: '4px', cursor: 'pointer' }}>PAY VIA GOOGLE PAY (₹2499)</button>
                    </div>

                    <div style={{ border: '1px solid #a855f7', borderRadius: '6px', padding: '15px', backgroundColor: 'rgba(168, 85, 247, 0.05)' }}>
                        <h3 style={{ color: '#a855f7', margin: '0 0 10px 0' }}>20% PROFIT SHARING PLAN</h3>
                        <ul style={{ color: 'var(--text-white)', fontSize: '12px', textAlign: 'left', margin: '0 0 15px 0', paddingLeft: '20px' }}>
                            <li>No Upfront Monthly Fees</li>
                            <li>Unlock EVERYTHING (All Strategies & Scenarios)</li>
                            <li>Pay 20% commission ONLY on Realized Profits</li>
                        </ul>
                        <button onClick={requestCommission} style={{ width: '100%', padding: '10px', backgroundColor: '#a855f7', color: 'white', fontWeight: 'bold', border: 'none', borderRadius: '4px', cursor: 'pointer' }}>REQUEST ACTIVATION FROM ADMIN</button>
                    </div>
                </div>

                <button onClick={onClose} style={{ marginTop: '20px', padding: '8px 20px', background: 'transparent', border: '1px solid var(--border-main)', color: 'var(--text-main)', borderRadius: '4px', cursor: 'pointer' }}>
                    CANCEL
                </button>
            </div>
        </div>
    )
}

export const CoaMatrix = ({ scenario }) => {
    const activeCol = parseInt(String(scenario).replace(/\D/g, '') || "1");
    const thStyle = (col) => ({ opacity: activeCol === col ? 1 : 0.4, padding: '8px', border: '1px solid #ccc', fontWeight: 'bold', fontSize: '14px', backgroundColor: '#f0f0f0' });
    const tdStyle = (col, isGreen, isArrow) => ({ opacity: activeCol === col ? 1 : 0.4, padding: '10px 5px', border: '1px solid #ccc', fontSize: isArrow ? '18px' : '11px', fontWeight: 'bold', backgroundColor: isGreen ? '#4caf50' : (isArrow ? '#fff' : '#f44336'), color: isArrow ? 'black' : 'white', boxShadow: activeCol === col ? 'inset 0 0 0 2px black' : 'none' });

    return (
        <div style={{ overflowX: 'auto', paddingBottom: '10px' }}>
            <table style={{ width: '100%', minWidth: '700px', borderCollapse: 'collapse', textAlign: 'center', backgroundColor: 'white' }}>
                <thead><tr><th style={{ padding: '8px', border: '1px solid #ccc' }}></th>{[1, 2, 3, 4, 5, 6, 7, 8, 9].map(i => <th key={i} style={thStyle(i)}>{i}</th>)}</tr></thead>
                <tbody>
                    <tr><td style={{ padding: '8px', border: '1px solid #ccc', fontWeight: 'bold', fontSize: '11px', whiteSpace: 'nowrap' }}>Trading @ EOS</td><td style={tdStyle(1, true, false)}>CE</td><td style={tdStyle(2, true, false)}>CE</td><td style={tdStyle(3, true, false)}>Buy CE from<br/>Every EOS or EOD</td><td style={tdStyle(4, false, false)}>CE</td><td style={tdStyle(5, true, false)}>Buy CE from<br/>Every EOS or EOD</td><td style={tdStyle(6, false, false)}>CE</td><td style={tdStyle(7, true, false)}>CE</td><td style={tdStyle(8, false, false)}>CE</td><td style={tdStyle(9, false, false)}>CE</td></tr>
                    <tr><td style={{ padding: '8px', border: '1px solid #ccc', fontWeight: 'bold', fontSize: '12px' }}>Support</td><td style={tdStyle(1, false, true)}>Strong</td><td style={tdStyle(2, false, true)}>Strong</td><td style={tdStyle(3, false, true)}>Strong</td><td style={tdStyle(4, false, true)}>⬆️</td><td style={tdStyle(5, false, true)}>⬇️</td><td style={tdStyle(6, false, true)}>⬆️</td><td style={tdStyle(7, false, true)}>⬇️</td><td style={tdStyle(8, false, true)}>⬆️</td><td style={tdStyle(9, false, true)}>⬇️</td></tr>
                    <tr><td style={{ padding: '8px', border: '1px solid #ccc', fontWeight: 'bold', fontSize: '12px' }}>Resistance</td><td style={tdStyle(1, false, true)}>Strong</td><td style={tdStyle(2, false, true)}>⬆️</td><td style={tdStyle(3, false, true)}>⬇️</td><td style={tdStyle(4, false, true)}>Strong</td><td style={tdStyle(5, false, true)}>Strong</td><td style={tdStyle(6, false, true)}>⬆️</td><td style={tdStyle(7, false, true)}>⬇️</td><td style={tdStyle(8, false, true)}>⬇️</td><td style={tdStyle(9, false, true)}>⬆️</td></tr>
                    <tr><td style={{ padding: '8px', border: '1px solid #ccc', fontWeight: 'bold', fontSize: '11px', whiteSpace: 'nowrap' }}>Trading @ EOR</td><td style={tdStyle(1, true, false)}>PE</td><td style={tdStyle(2, true, false)}>Buy PE from<br/>Every EOR or EOD</td><td style={tdStyle(3, false, false)}>PE</td><td style={tdStyle(4, true, false)}>Buy PE from<br/>Every EOR or EOD</td><td style={tdStyle(5, false, false)}>PE</td><td style={tdStyle(6, true, false)}>PE</td><td style={tdStyle(7, true, false)}>PE</td><td style={tdStyle(8, true, false)}>PE</td><td style={tdStyle(9, true, false)}>PE</td></tr>
                </tbody>
            </table>
        </div>
    );
};

export const HistoryModal = ({ isOpen, onClose, selectedCoin, scenario, historyData, magicalLines }) => {
    const [activeTab, setActiveTab] = useState('SCENARIO');

    if (!isOpen) return null;
    const historyList = historyData || [];
    const ml = magicalLines || {};

    return (
        <div style={{ position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: 'rgba(0,0,0,0.7)', display: 'flex', justifyContent: 'center', alignItems: 'center', zIndex: 9999, padding: '10px' }}>
            <div style={{ backgroundColor: 'white', color: 'black', width: '100%', maxWidth: '1050px', borderRadius: '8px', overflow: 'hidden', display: 'flex', flexDirection: 'column', maxHeight: '90vh', boxShadow: '0 10px 25px rgba(0,0,0,0.5)' }}>
                
                <div style={{ padding: '12px 20px', borderBottom: '1px solid #ddd', display: 'flex', justifyContent: 'space-between', alignItems: 'center', backgroundColor: '#f8f9fa' }}>
                    <h3 style={{ margin: 0, fontSize: '16px', fontWeight: '900', color: '#111827' }}>
                        LTP Calculator – {selectedCoin} IS {ml.ScenarioName || `SCENARIO ${scenario || '1'}`}
                    </h3>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '15px' }}>
                        <span style={{ fontSize: '12px', fontWeight: 'bold', color: '#374151' }}>🕒 {new Date().toLocaleTimeString()}</span>
                        <button onClick={onClose} style={{ background: '#2563eb', color: 'white', border: 'none', padding: '6px 16px', borderRadius: '4px', cursor: 'pointer', fontWeight: 'bold' }}>CLOSE</button>
                    </div>
                </div>

                <div style={{ display: 'flex', borderBottom: '2px solid #ddd', backgroundColor: '#f4f6f9' }}>
                    <button onClick={() => setActiveTab('SCENARIO')} style={{ flex: 1, padding: '12px', background: activeTab === 'SCENARIO' ? '#ffffff' : 'transparent', color: activeTab === 'SCENARIO' ? '#2563eb' : '#6b7280', border: 'none', borderBottom: activeTab === 'SCENARIO' ? '3px solid #2563eb' : 'none', fontWeight: '900', cursor: 'pointer', fontSize: '13px' }}>
                        {scenario ? `SCENARIO ${scenario}` : 'SCENARIO'}
                    </button>
                    <button onClick={() => setActiveTab('RESISTANCE')} style={{ flex: 1, padding: '12px', background: activeTab === 'RESISTANCE' ? '#10b981' : 'transparent', color: activeTab === 'RESISTANCE' ? '#ffffff' : '#6b7280', border: 'none', borderBottom: activeTab === 'RESISTANCE' ? '3px solid #047857' : 'none', fontWeight: '900', cursor: 'pointer', fontSize: '13px' }}>
                        RESISTANCE
                    </button>
                    <button onClick={() => setActiveTab('SUPPORT')} style={{ flex: 1, padding: '12px', background: activeTab === 'SUPPORT' ? '#10b981' : 'transparent', color: activeTab === 'SUPPORT' ? '#ffffff' : '#6b7280', border: 'none', borderBottom: activeTab === 'SUPPORT' ? '3px solid #047857' : 'none', fontWeight: '900', cursor: 'pointer', fontSize: '13px' }}>
                        SUPPORT
                    </button>
                </div>

                <div style={{ padding: '15px', overflowY: 'auto', flex: 1, backgroundColor: '#ffffff' }}>
                    <div style={{ display: 'flex', gap: '10px', marginBottom: '15px', flexWrap: 'wrap' }}>
                        <div style={{ flex: 1, backgroundColor: '#dc2626', color: 'white', padding: '10px 15px', borderRadius: '4px', fontSize: '12px', display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '5px' }}>
                            <div>Risky Resistance : <b>{fmt(ml.R_Risk_Val)}</b></div>
                            <div>Moderate Resistance : <b>{fmt(ml.R_Mod_Val)}</b></div>
                            <div>Max Pain : <b>{fmt(ml.R_MP_Val)}</b></div>
                            <div>Max Gain : <b>{fmt(ml.R_MG_Val)}</b></div>
                        </div>
                        <div style={{ flex: 1, backgroundColor: '#16a34a', color: 'white', padding: '10px 15px', borderRadius: '4px', fontSize: '12px', display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '5px' }}>
                            <div>Risky Support : <b>{fmt(ml.S_Risk_Val)}</b></div>
                            <div>Moderate Support : <b>{fmt(ml.S_Mod_Val)}</b></div>
                            <div>Max Pain : <b>{fmt(ml.S_MP_Val)}</b></div>
                            <div>Max Gain : <b>{fmt(ml.S_MG_Val)}</b></div>
                        </div>
                    </div>

                    {activeTab === 'SCENARIO' && (
                        <div style={{ textAlign: 'center' }}>
                            <CoaMatrix scenario={scenario} /> 
                        </div>
                    )}

                    {activeTab !== 'SCENARIO' && (
                        <div style={{ overflowX: 'auto' }}>
                            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'center', fontSize: '11px', minWidth: '900px' }}>
                                <thead>
                                    <tr style={{ backgroundColor: '#1e293b', color: 'white' }}>
                                        <th style={{ padding: '10px', border: '1px solid #cbd5e1' }}>Time</th>
                                        <th style={{ padding: '10px', border: '1px solid #cbd5e1' }}>Spot price</th>
                                        <th style={{ padding: '10px', border: '1px solid #cbd5e1' }}>Spot Reversal</th>
                                        <th style={{ padding: '10px', border: '1px solid #cbd5e1' }}>Fno price</th>
                                        <th style={{ padding: '10px', border: '1px solid #cbd5e1' }}>Future Reversal</th>
                                        <th style={{ padding: '10px', border: '1px solid #cbd5e1' }}>{activeTab}</th>
                                        <th style={{ padding: '10px', border: '1px solid #cbd5e1' }}>Shifted</th>
                                        <th style={{ padding: '10px', border: '1px solid #cbd5e1' }}>Direction</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {historyList.length > 0 ? (
                                        historyList.map((h, i) => (
                                            <tr key={i} style={{ backgroundColor: i % 2 === 0 ? '#f8fafc' : '#ffffff' }}>
                                                <td style={{ padding: '8px', border: '1px solid #cbd5e1', whiteSpace: 'nowrap' }}>{h.time || '-'}</td>
                                                <td style={{ padding: '8px', border: '1px solid #cbd5e1', fontWeight: 'bold' }}>{h.spot_price || '-'}</td>
                                                <td style={{ padding: '8px', border: '1px solid #cbd5e1', whiteSpace: 'pre-line', textAlign: 'left', lineHeight: '1.4' }}>{h.spot_reversal || 'EOS: -\nEOS +1: -\nEOS -1: -'}</td>
                                                <td style={{ padding: '8px', border: '1px solid #cbd5e1' }}>{h.fno_price || '-'}</td>
                                                <td style={{ padding: '8px', border: '1px solid #cbd5e1', whiteSpace: 'pre-line', textAlign: 'left', lineHeight: '1.4' }}>{h.future_reversal || 'EOS: -\nEOS +1: -\nEOS -1: -'}</td>
                                                <td style={{ padding: '8px', border: '1px solid #cbd5e1', fontWeight: 'bold' }}>{h.support_resistance_text || '-'}</td>
                                                <td style={{ padding: '8px', border: '1px solid #cbd5e1', color: '#1d4ed8', fontWeight: 'bold', backgroundColor: '#eff6ff' }}>{h.shifted || 'WEAK TOWARDS TOP'}</td>
                                                <td style={{ padding: '8px', border: '1px solid #cbd5e1', color: (h.direction || "").toLowerCase() === 'bullish' ? '#16a34a' : '#dc2626', fontWeight: 'bold' }}>
                                                    {h.direction || 'Bullish'}
                                                </td>
                                            </tr>
                                        ))
                                    ) : (
                                        <tr>
                                            <td colSpan="8" style={{ padding: '30px', color: '#6b7280', fontSize: '13px' }}>
                                                ⏳ Waiting for {activeTab} history logs to populate...
                                            </td>
                                        </tr>
                                    )}
                                </tbody>
                            </table>
                        </div>
                    )}
                </div>
            </div>
        </div>
    );
};

// 🔥 NAYA OPTIMIZED COLORFUL OPTION CHAIN VIEWER 🔥
export const OptionChainViewer = ({ htmlString, coin, liveSpotPrice }) => {
  const iframeRef = useRef(null);
  const isFirstLoad = useRef(true); 
  const lastScrollX = useRef(0);
  const lastScrollY = useRef(0);
  const currentCoin = useRef(coin);
  const prevSpotPrice = useRef(liveSpotPrice);
  const lastHtmlRef = useRef(""); // 🔥 Memory Leak bachane ke liye

  useEffect(() => {
    if (currentCoin.current !== coin) {
        isFirstLoad.current = true;
        lastScrollX.current = 0;
        lastScrollY.current = 0;
        currentCoin.current = coin;
        lastHtmlRef.current = ""; 
    }

    if (!iframeRef.current || !htmlString) return;
    
    // 🔥 MEMORY LEAK FIX: Agar HTML data change nahi hua hai, toh faltu me paint mat karo
    if (lastHtmlRef.current === htmlString) return; 

    const win = iframeRef.current.contentWindow;
    if (!win) return;
    const doc = win.document;
    
    const wrapper = doc.querySelector('.table-wrapper');
    if (wrapper && wrapper.scrollLeft > 0) {
        lastScrollX.current = wrapper.scrollLeft;
    }
    const currentY = win.scrollY || doc.documentElement?.scrollTop || doc.body?.scrollTop || 0;
    if (currentY > 0) lastScrollY.current = currentY;

    // HTML Paint karein
    doc.open(); 
    doc.write(htmlString); 
    doc.close();

    lastHtmlRef.current = htmlString; // Naya HTML save karein

    const restoreScroll = () => {
        const newWrapper = doc.querySelector('.table-wrapper');
        if (newWrapper && lastScrollX.current > 0) {
            newWrapper.scrollLeft = lastScrollX.current;
        }
        if (win && win.scrollTo && lastScrollY.current > 0) {
            win.scrollTo(0, lastScrollY.current);
        }
    };

    const centerSpot = () => {
        const tds = doc.getElementsByTagName('td');
        for (let i = 0; i < tds.length; i++) {
            if (tds[i].innerHTML.includes('SPOT')) {
                tds[i].scrollIntoView({ behavior: 'auto', block: 'center', inline: 'center' });
                isFirstLoad.current = false;
                setTimeout(() => {
                    const w = doc.querySelector('.table-wrapper');
                    if (w) lastScrollX.current = w.scrollLeft;
                    lastScrollY.current = win.scrollY || doc.documentElement?.scrollTop || doc.body?.scrollTop || 0;
                }, 100);
                break;
            }
        }
    };

    if (isFirstLoad.current) {
        setTimeout(centerSpot, 100);
        setTimeout(centerSpot, 300);
        setTimeout(centerSpot, 600);
    } else {
        setTimeout(restoreScroll, 50);
        setTimeout(restoreScroll, 150);
        setTimeout(restoreScroll, 300);
        setTimeout(restoreScroll, 600);
    }

    const handleScroll = () => {
        const w = doc.querySelector('.table-wrapper');
        if (w) lastScrollX.current = w.scrollLeft;
        lastScrollY.current = win.scrollY || doc.documentElement?.scrollTop || doc.body?.scrollTop || 0;
    };

    const scrollTimeout = setTimeout(() => {
        if (win) win.addEventListener('scroll', handleScroll, { passive: true });
        const w = doc.querySelector('.table-wrapper');
        if (w) w.addEventListener('scroll', handleScroll, { passive: true });
    }, 1000);

    return () => {
        clearTimeout(scrollTimeout);
        if (win) win.removeEventListener('scroll', handleScroll);
        const w = doc.querySelector('.table-wrapper');
        if (w) w.removeEventListener('scroll', handleScroll);
    }
  }, [htmlString, coin]);

  // 🔥 FAST SPOT PRICE UPDATER (Chart ki speed me center price update karega)
  useEffect(() => {
      if (!iframeRef.current || !liveSpotPrice || !htmlString) return;
      const win = iframeRef.current.contentWindow;
      if (!win) return;
      const doc = win.document;

      const tds = doc.getElementsByTagName('td');
      for (let i = 0; i < tds.length; i++) {
          if (tds[i].innerHTML.includes('SPOT')) {
              const formattedPrice = Number(liveSpotPrice).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
              tds[i].innerHTML = `SPOT<br>$${formattedPrice}`;
              
              if (liveSpotPrice > prevSpotPrice.current && prevSpotPrice.current !== 0) {
                  tds[i].style.color = '#10b981'; 
                  tds[i].style.borderColor = '#10b981';
                  tds[i].style.boxShadow = '0 0 10px #10b981';
              } else if (liveSpotPrice < prevSpotPrice.current && prevSpotPrice.current !== 0) {
                  tds[i].style.color = '#ef4444'; 
                  tds[i].style.borderColor = '#ef4444';
                  tds[i].style.boxShadow = '0 0 10px #ef4444';
              }
              
              setTimeout(() => {
                  if (tds[i]) {
                      tds[i].style.color = '#d32f2f';
                      tds[i].style.borderColor = '#d32f2f';
                      tds[i].style.boxShadow = 'none';
                  }
              }, 400);

              prevSpotPrice.current = liveSpotPrice;
              break;
          }
      }
  }, [liveSpotPrice, htmlString]); 

  if (!htmlString) return <div style={{ color: '#ffff00', padding: '20px', textAlign: 'center' }}>⏳ Fetching Live {coin} Options Data...</div>;
  
  return (
    <div style={{ width: '100%', height: '450px', backgroundColor: 'var(--bg-main)', borderRadius: '6px', border: '1px solid var(--border-main)', overflow: 'hidden', display: 'flex', justifyContent: 'center' }}>
      <iframe ref={iframeRef} style={{ width: '100%', height: '100%', border: 'none', backgroundColor: '#f4f6f9' }} title={`${coin} Option Chain`} />
    </div>
  );
};

export const LiveChart = ({ symbol, data, currentUser, theme, selectedExpiry, isOption = false }) => {
  const chartContainerRef = useRef();
  const chartRef = useRef(null);
  const seriesRef = useRef(null);
  const priceLinesRef = useRef([]);
  const currentCandleRef = useRef(null);
  const chartDataRef = useRef([]); 
  const [timeLeft, setTimeLeft] = useState("");
  const [timerPos, setTimerPos] = useState(-100); 

  // 🔥 UPDATE 1: NEW STRATEGIES ARRAY FOR DROPDOWN
  const strategies = [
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

  const resolution = '1m';
  const timeStep = 60; 

  useEffect(() => {
    if (!chartContainerRef.current) return;
    const chart = createChart(chartContainerRef.current, {
      layout: { background: { type: 'solid', color: theme === 'dark' ? '#000000' : '#ffffff' }, textColor: theme === 'dark' ? '#38bdf8' : '#0f172a' },
      grid: { vertLines: { visible: false }, horzLines: { visible: false } },
      width: chartContainerRef.current.clientWidth, height: 320,
      timeScale: { timeVisible: true, secondsVisible: false },
      crosshair: { mode: 0 }, 
      localization: { timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone }
    });
    
    const candlestickSeries = chart.addSeries(CandlestickSeries, { 
        upColor: '#0ecb81', 
        downColor: '#f6465d', 
        borderVisible: false, 
        wickUpColor: '#0ecb81', 
        wickDownColor: '#f6465d' 
    });

    const end_t = Math.floor(Date.now() / 1000);
    const start_t = end_t - (1440 * 60); 
    const deltaApiUrl = `https://api.india.delta.exchange/v2/history/candles?symbol=${symbol}&resolution=${resolution}&start=${start_t}&end=${end_t}`;

    fetch(deltaApiUrl).then(res => res.json()).then(response => {
        if (response && response.success && response.result) {
          const rawHistory = response.result.map(c => ({ time: parseInt(c.time), open: parseFloat(c.open), high: parseFloat(c.high), low: parseFloat(c.low), close: parseFloat(c.close) })).sort((a, b) => a.time - b.time); 
          if (rawHistory.length === 0) return;

          const historyMap = {};
          rawHistory.forEach(c => { historyMap[c.time - (c.time % timeStep)] = c; });
          const firstCandleTime = rawHistory[0].time - (rawHistory[0].time % timeStep);
          const lastCandleTime = rawHistory[rawHistory.length - 1].time - (rawHistory[rawHistory.length - 1].time % timeStep);

          const filledHistory = [];
          let lastKnownClose = rawHistory[0].close;

          for (let t = firstCandleTime; t <= lastCandleTime; t += timeStep) {
              if (historyMap[t]) {
                  filledHistory.push({ time: t, open: historyMap[t].open, high: historyMap[t].high, low: historyMap[t].low, close: historyMap[t].close });
                  lastKnownClose = historyMap[t].close;
              } else {
                  filledHistory.push({ time: t, open: lastKnownClose, high: lastKnownClose, low: lastKnownClose, close: lastKnownClose });
              }
          }

          chartDataRef.current = filledHistory; 
          candlestickSeries.setData(filledHistory);
          if (filledHistory.length > 0) currentCandleRef.current = filledHistory[filledHistory.length - 1];
        }
    }).catch(e => console.log("Candle fetch error for", symbol, e));

    chartRef.current = chart; seriesRef.current = candlestickSeries;
    const handleResize = () => { if (chartRef.current && chartContainerRef.current) chartRef.current.applyOptions({ width: chartContainerRef.current.clientWidth }); };
    window.addEventListener('resize', handleResize);
    return () => { window.removeEventListener('resize', handleResize); if (chartRef.current) { chartRef.current.remove(); chartRef.current = null; } };
  }, [symbol, resolution, timeStep]);

  useEffect(() => {
    if (chartRef.current) chartRef.current.applyOptions({ layout: { background: { type: 'solid', color: theme === 'dark' ? '#000000' : '#ffffff' }, textColor: theme === 'dark' ? '#38bdf8' : '#0f172a' } });
  }, [theme]);

  useEffect(() => {
    let liveLTP = 0;
    if (isOption && symbol && symbol.includes('-')) {
      const coinName = symbol.split('-')[1];
      const chainList = data?.options?.[coinName]?.chain_data?.[selectedExpiry];
      if (chainList) {
          const optMatch = chainList.find(c => c.ce_symbol === symbol || c.pe_symbol === symbol);
          if (optMatch) liveLTP = symbol.startsWith('C-') ? (optMatch.ce_ltp || 0) : (optMatch.pe_ltp || 0);
      }
    } 
    if (!liveLTP && data?.tickers?.[symbol]?.ltp) liveLTP = data.tickers[symbol].ltp;

    if (seriesRef.current && liveLTP) {
      try {
        const price = liveLTP;
        const now = Math.floor(Date.now() / 1000); 
        const candleTime = now - (now % timeStep); 
        
        const coordinate = seriesRef.current.priceToCoordinate(price);
        if(coordinate !== null && coordinate !== undefined) setTimerPos(coordinate);
        
        if (!currentCandleRef.current || currentCandleRef.current.time < candleTime) {
          if (currentCandleRef.current && (candleTime - currentCandleRef.current.time) > timeStep) {
              for (let t = currentCandleRef.current.time + timeStep; t < candleTime; t += timeStep) {
                  const flatCandle = { time: t, open: currentCandleRef.current.close, high: currentCandleRef.current.close, low: currentCandleRef.current.close, close: currentCandleRef.current.close };
                  chartDataRef.current.push(flatCandle); seriesRef.current.update(flatCandle);
              }
          }
          const newCandle = { time: candleTime, open: price, high: price, low: price, close: price };
          currentCandleRef.current = newCandle; chartDataRef.current.push(newCandle);
          if (chartDataRef.current.length > 500) chartDataRef.current.shift();
          seriesRef.current.update(newCandle); 
        } else if (currentCandleRef.current.time === candleTime) {
          currentCandleRef.current.close = price;
          if (price > currentCandleRef.current.high) currentCandleRef.current.high = price;
          if (price < currentCandleRef.current.low) currentCandleRef.current.low = price;
          chartDataRef.current[chartDataRef.current.length - 1] = currentCandleRef.current;
          seriesRef.current.update(currentCandleRef.current);
        }
      } catch (err) {}
    }
  }, [data?.tickers, data?.options, symbol, isOption, selectedExpiry, timeStep]);

  useEffect(() => {
    const interval = setInterval(() => {
        const now = Math.floor(Date.now() / 1000);
        const currentCandleStart = now - (now % timeStep);
        const diff = (currentCandleStart + timeStep) - now;
        const m = Math.floor(diff / 60); const s = diff % 60;
        setTimeLeft(`${m < 10 ? '0' : ''}${m}:${s < 10 ? '0' : ''}${s}`);

        if (currentCandleRef.current && seriesRef.current) {
            if (currentCandleStart > currentCandleRef.current.time) {
                for (let t = currentCandleRef.current.time + timeStep; t <= currentCandleStart; t += timeStep) {
                    const flatCandle = { time: t, open: currentCandleRef.current.close, high: currentCandleRef.current.close, low: currentCandleRef.current.close, close: currentCandleRef.current.close };
                    currentCandleRef.current = flatCandle; chartDataRef.current.push(flatCandle);
                    if (chartDataRef.current.length > 500) chartDataRef.current.shift();
                    seriesRef.current.update(flatCandle);
                }
            }
        }
    }, 1000); return () => clearInterval(interval);
  }, [timeStep]);

  useEffect(() => {
    if (!seriesRef.current) return;
    try {
        priceLinesRef.current.forEach(line => {
            try { seriesRef.current.removePriceLine(line); } catch(e) {}
        });
        priceLinesRef.current = [];
        
        const parsePrice = (val) => {
            if (typeof val === 'number') return val;
            if (!val || val === '-') return null;
            const num = parseFloat(val.toString().replace(/[^0-9.]/g, ''));
            return isNaN(num) ? null : num;
        };

        const userTrades = data?.active_trades?.[symbol]?.[currentUser];
        const hasActiveTrade = userTrades && (Array.isArray(userTrades) ? userTrades.length > 0 : Object.keys(userTrades).length > 0);

        if (hasActiveTrade) {
          const tradesArray = Array.isArray(userTrades) ? userTrades : [userTrades];
          tradesArray.forEach(trade => {
            const isTriggered = trade.is_triggered;
            
            if (isTriggered) {
                const entryPrice = parsePrice(trade.entry_price || trade.entry);
                const slPrice = parsePrice(trade.sl);
                
                if (entryPrice) {
                    priceLinesRef.current.push(seriesRef.current.createPriceLine({
                      price: entryPrice,
                      color: isOption ? '#00b0ff' : '#10b981',
                      title: isOption ? `🔵 ${trade.qty || 1} @ $${entryPrice}` : `🟢 ENTRY`,
                      lineWidth: 2,
                      lineStyle: 0,
                      axisLabelVisible: true
                    }));
                }
                
                if (slPrice) {
                    priceLinesRef.current.push(seriesRef.current.createPriceLine({
                      price: slPrice,
                      color: '#ef4444',
                      title: `🛡️ SL $${slPrice}`,
                      lineWidth: 2,
                      lineStyle: 2,
                      axisLabelVisible: true
                    }));
                }
                
                try {
                    if (trade.targets && typeof trade.targets === 'object') {
                        let stage = parseInt(trade.current_stage) || 0;
                        let nextTargets = [stage + 1]; 
                        
                        nextTargets.forEach(key => {
                            let targetVal = trade.targets[key] || trade.targets[String(key)];
                            if (targetVal !== undefined && targetVal !== null) {
                                const tpPrice = parsePrice(targetVal);
                                if (tpPrice) {
                                    priceLinesRef.current.push(seriesRef.current.createPriceLine({
                                      price: tpPrice,
                                      color: '#3b82f6',
                                      title: `🎯 TP ${key}`,
                                      lineWidth: 2,
                                      lineStyle: 1,
                                      axisLabelVisible: true
                                    }));
                                }
                            }
                        });
                    }
                } catch (error) { console.error("Target logic error:", error); }
            }
          });
        }

        if (!isOption && !hasActiveTrade && data?.setups?.[symbol]) {
            const setup = data.setups[symbol];
            if (setup.status && setup.status.includes('DETECTED')) {
                const sEntry = parsePrice(setup.entry);
                if (sEntry) {
                    priceLinesRef.current.push(seriesRef.current.createPriceLine({ 
                        price: sEntry, color: '#f59e0b', title: `⏳ PEND ENTRY`, lineWidth: 2, lineStyle: 2, axisLabelVisible: true 
                    }));
                }
            }
        }

        if (!isOption) {
            const coinName = (symbol || "").replace("USD", "").replace("USDT", "");
            const coinExpiries = data?.options?.[coinName]?.expiries || [];
            const activeExpiry = coinExpiries.includes(selectedExpiry) ? selectedExpiry : coinExpiries[0];
            const magicalLines = data?.options?.[coinName]?.reversals_data?.[activeExpiry];

            if (magicalLines) {
              const scenario = parseInt(magicalLines.Scenario, 10);
              const showSupLines = [1, 3, 5, 7, 8, 9].includes(scenario); 
              const showResLines = [1, 2, 4, 6, 8, 9].includes(scenario); 


              const linesData = [
                 { val: magicalLines.S_MG_Val, ui: magicalLines.S_MG_UI, defColor: '#0ecb81', title: 'S Max Gain', style: 2, type: 'S', show: showSupLines },
                 { val: magicalLines.S_MP_Val, ui: magicalLines.S_MP_UI, defColor: '#0ecb81', title: 'S Max Pain', style: 2, type: 'S', show: showSupLines },
                 { val: magicalLines.S_Mod_Val, ui: magicalLines.S_Mod_UI, defColor: '#0ecb81', title: 'S Moderate', style: 0, type: 'S', show: showSupLines },
                 { val: magicalLines.S_Risk_Val, ui: magicalLines.S_Risk_UI, defColor: '#0ecb81', title: 'S Risky', style: 0, type: 'S', show: showSupLines },
                 
                 { val: magicalLines.R_MG_Val, ui: magicalLines.R_MG_UI, defColor: '#f6465d', title: 'R Max Gain', style: 2, type: 'R', show: showResLines },
                 { val: magicalLines.R_MP_Val, ui: magicalLines.R_MP_UI, defColor: '#f6465d', title: 'R Max Pain', style: 2, type: 'R', show: showResLines },
                 { val: magicalLines.R_Mod_Val, ui: magicalLines.R_Mod_UI, defColor: '#f6465d', title: 'R Moderate', style: 0, type: 'R', show: showResLines },
                 { val: magicalLines.R_Risk_Val, ui: magicalLines.R_Risk_UI, defColor: '#f6465d', title: 'R Risky', style: 0, type: 'R', show: showResLines },
              ];

              linesData.forEach(l => {
                  if (l.val > 0 && l.show && !(l.ui || "").includes("Break") && !(l.ui || "").includes("NA")) {
                      priceLinesRef.current.push(seriesRef.current.createPriceLine({
                          price: Number(l.val), color: l.defColor, title: l.title, lineWidth: 2, lineStyle: l.style, axisLabelVisible: true
                      }));
                  }
              });

              const myData = data?.users?.[currentUser] || {};
              const showDCalls = myData.strategy_switches?.['TEST D1 CALL'] || myData.strategy_switches?.['OPTION SELLING CE'];
              const showDPuts = myData.strategy_switches?.['TEST D1 PUT'] || myData.strategy_switches?.['OPTION SELLING PE'];

              if (showDCalls && magicalLines.D_Calls && Array.isArray(magicalLines.D_Calls)) {
                  magicalLines.D_Calls.forEach((val, idx) => {
                      if (val > 0) {
                          priceLinesRef.current.push(seriesRef.current.createPriceLine({ price: Number(val), color: '#2962FF', title: `D${idx + 1} Call`, lineWidth: 2, lineStyle: 1, axisLabelVisible: true }));
                      }
                  });
              }
              if (showDPuts && magicalLines.D_Puts && Array.isArray(magicalLines.D_Puts)) {
                  magicalLines.D_Puts.forEach((val, idx) => {
                      if (val > 0) {
                          priceLinesRef.current.push(seriesRef.current.createPriceLine({ price: Number(val), color: '#2962FF', title: `D${idx + 1} Put`, lineWidth: 2, lineStyle: 1, axisLabelVisible: true }));
                      }
                  });
              }
            }
        }
    } catch(err) {
        console.error("Line plotting error blocked to prevent crash:", err);
    }
  }, [data?.active_trades, data?.options, data?.setups, symbol, currentUser, selectedExpiry, isOption]);

  return (
    <div style={{ position: 'relative', width: '100%', height: '320px', borderRadius: '4px', overflow: 'hidden', border: '1px solid var(--border-main)' }}>
       <div ref={chartContainerRef} style={{ width: '100%', height: '100%' }} />
       {timerPos > -100 && (
          <div style={{ position: 'absolute', right: '2px', top: `${timerPos + 12}px`, backgroundColor: '#10b981', color: 'black', fontSize: '10px', padding: '2px 4px', borderRadius: '2px', pointerEvents: 'none', zIndex: 50, boxShadow: '0 2px 4px rgba(0,0,0,0.5)', transition: 'top 0.1s linear' }}>
            {timeLeft}
          </div>
       )}
    </div>
  );
};
