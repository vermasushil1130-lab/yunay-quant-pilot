// App.jsx
import React, { useState, useEffect, useRef } from 'react';
import { ToastContainer, toast } from 'react-toastify';
import 'react-toastify/dist/ReactToastify.css';

import { API_URL, WS_URL, QP_API_BASE } from './app2'; 

import { 
  ToggleSwitch, TerminalClock, PriceTicker, ErrorBoundary, 
  UpgradeModal, HistoryModal, OptionChainViewer, LiveChart 
} from './App1';

import { 
  messaging, getToken, onMessage, getAuthHeaders, 
  SymbolPriceTicker, AuthScreen, Backtest, AnalyticsPanel, SettingsPanel 
} from './App0';

const MatrixApp = () => {
  const [data, setData] = useState(null);
  const [analyticsData, setAnalyticsData] = useState([]); 
  const [currentUser, setCurrentUser] = useState(localStorage.getItem("quantum_user") || null);
  const [serverIp, setServerIp] = useState("Fetching...");
  const [authMode, setAuthMode] = useState("login"); 
  const [authForm, setAuthForm] = useState({ username: "", password: "" });
  const [authMsg, setAuthMsg] = useState("");
  const [showKeys, setShowKeys] = useState(false);
  const [showAIModal, setShowAIModal] = useState(false); 
  
  const [showChat, setShowChat] = useState(false);
  const [chatMessages, setChatMessages] = useState([{ role: 'ai', text: "Hello! Main Yunay Copilot hoon. Aaj market mein main aapki kya madad karoon? 🚀" }]);
  const [chatInput, setChatInput] = useState("");
  const [isChatLoading, setIsChatLoading] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const chatEndRef = useRef(null);

  const savedTimeframe = localStorage.getItem("quantum_timeframe") || '1m';

  const [configForm, setConfigForm] = useState({ 
    api_key: '', api_secret: '', gemini_api_key: '', risk_mode: false, risk_value: 1000, 
    is_paper_trading: false, timeframe_mode: savedTimeframe, btc_qty: 4, eth_qty: 4, xaut_qty: 4, 
    btc_opt_base_qty: 1, btc_opt_avg_qty: 2, eth_opt_base_qty: 1, eth_opt_avg_qty: 2, 
    xaut_opt_base_qty: 1, xaut_opt_avg_qty: 2, telegram_chat_id: '', fcm_token: '', loaded: false 
  });
  
  const [activeNav, setActiveNav] = useState("DASHBOARD");

  const [strategyUIList, setStrategyUIList] = useState([]);
  const [showHistoryModal, setShowHistoryModal] = useState(false); 
  const [showUpgradeModal, setShowUpgradeModal] = useState(false); 
  const [fetchErrorMsg, setFetchErrorMsg] = useState("");
  const [voiceEnabled, setVoiceEnabled] = useState(false);
  const [screenAuto, setScreenAuto] = useState(true);
  const [wsConnected, setWsConnected] = useState(false);
  const [theme, setTheme] = useState(localStorage.getItem("quantum_theme") || "dark");
  const [selectedCoin, setSelectedCoin] = useState("BTC");
  const [selectedExpiry, setSelectedExpiry] = useState("");
  const [isTabActive, setIsTabActive] = useState(!document.hidden);

  useEffect(() => {
      const handleVisibilityChange = () => {
          setIsTabActive(!document.hidden);
      };
      document.addEventListener("visibilitychange", handleVisibilityChange);
      return () => document.removeEventListener("visibilitychange", handleVisibilityChange);
  }, []);

  useEffect(() => {
      localStorage.setItem("quantum_theme", theme);
      document.body.style.backgroundColor = theme === 'dark' ? '#000000' : '#f3f4f6';
      document.body.style.margin = "0";
  }, [theme]);
  
  const toggleTheme = () => setTheme(prev => prev === 'dark' ? 'light' : 'dark');

  useEffect(() => {
    if (showChat) {
      chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [chatMessages, showChat]);

  const speakText = (text) => {
    if ('speechSynthesis' in window) {
      window.speechSynthesis.cancel();
      const cleanText = text.replace(/[\u{1F600}-\u{1F64F}\u{1F300}-\u{1F5FF}\u{1F680}-\u{1F6FF}\u{2600}-\u{26FF}\u{2700}-\u{27BF}]/gu, '');
      const utterance = new SpeechSynthesisUtterance(cleanText);
      utterance.lang = 'hi-IN';
      utterance.rate = 1.0;
      window.speechSynthesis.speak(utterance);
    }
  };

  const handleVoiceInput = () => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      toast.error("Aapka browser Speech Recognition support nahi karta!");
      return;
    }

    const recognition = new SpeechRecognition();
    recognition.lang = 'hi-IN';
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;

    recognition.onstart = () => {
      setIsListening(true);
      toast.info("🎙️ Sun rahe hain... Boliye!");
    };

    recognition.onresult = (event) => {
      const speechText = event.results[0][0].transcript;
      setChatInput(speechText);
      setIsListening(false);
    };

    recognition.onerror = () => {
      setIsListening(false);
      toast.error("Voice recognize nahi ho payi. Dobara try karein.");
    };

    recognition.onend = () => {
      setIsListening(false);
    };

    recognition.start();
  };

  const handleSendMessage = async () => {
    if(!chatInput.trim() || !currentUser) return;
    const newMsg = { role: 'user', text: chatInput };
    setChatMessages(prev => [...prev, newMsg]);
    setChatInput("");
    setIsChatLoading(true);

    try {
        const res = await fetch(`${API_URL}/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message: newMsg.text, user: currentUser })
        });
        const data = await res.json();
        if(data.success) {
            setChatMessages(prev => [...prev, { role: 'ai', text: data.reply }]);
            speakText(data.reply); 
        } else {
            const errReply = "⚠️ Server error: " + data.reply;
            setChatMessages(prev => [...prev, { role: 'ai', text: errReply }]);
            speakText(errReply);
        }
    } catch (err) {
        const errReply = "⚠️ Connection lost with AI Brain.";
        setChatMessages(prev => [...prev, { role: 'ai', text: errReply }]);
        speakText(errReply);
    }
    setIsChatLoading(false);
  };

  const fetchData = () => {
    if (!currentUser) return;
    fetch(`${API_URL}/dashboard-data?user=${currentUser}`)
      .then(res => res.json())
      .then(fetchedData => { 
          setFetchErrorMsg(""); 
          setData(prev => ({
              ...fetchedData, 
              options: prev?.options || fetchedData?.options || {},
              active_trades: fetchedData?.active_trades || prev?.active_trades || {}
          }));
      })
      .catch((err) => { setFetchErrorMsg(err.toString()); });

    if (activeNav === "ANALYTICS") {
      fetchAnalytics();
    }
  };

  const fetchAnalytics = () => {
      if (!currentUser) return;
      fetch(`${API_URL}/analytics/${currentUser}`, { headers: getAuthHeaders() })
      .then(res => res.json())
      .then(resData => { if(resData.success) setAnalyticsData(resData.history || []); })
      .catch(e => console.log("Analytics Error", e));
  };

  useEffect(() => {
      if (activeNav === "ANALYTICS") fetchAnalytics();
  }, [activeNav]);

  useEffect(() => {
    if (currentUser && isTabActive) {
      fetchData();
      fetch(`${API_URL}/server-ip`).then(res => res.json()).then(d => setServerIp(d.ip)).catch(() => setServerIp("Offline"));
      fetch(`${API_URL}/strategy-config`).then(res => res.json()).then(c => setStrategyUIList(c.strategies || [])).catch(() => {});
        
      let ws; let isMounted = true; let reconnectTimeout;
      const connectWs = () => {
        if (!isMounted) return;
        ws = new WebSocket(WS_URL);
        ws.onopen = () => { setWsConnected(true); toast.success("Live Market Feed Connected!", { toastId: 'ws-connect' }); };
        ws.onmessage = (event) => {
          try {
            const liveData = JSON.parse(event.data);
            setData(prev => {
              if (!prev) return liveData;
              return { 
                  ...prev, 
                  tickers: liveData.tickers || prev.tickers || {}, 
                  active_trades: liveData.active_trades || prev.active_trades || {}, 
                  setups: liveData.setups || prev.setups || {}, 
                  logs: liveData.logs || prev.logs || [], 
                  users: liveData.users || prev.users || {},
                  options: prev.options,
                  ai_sentiment: liveData.ai_sentiment || prev.ai_sentiment
              };
            });
          } catch(e) {}
        };
        ws.onclose = () => { setWsConnected(false); if (isMounted) reconnectTimeout = setTimeout(connectWs, 3000); };
        ws.onerror = () => { setWsConnected(false); };
      };
      connectWs();
      const interval = setInterval(() => { if (screenAuto) fetchData(); }, 30000); 
      return () => { isMounted = false; clearInterval(interval); clearTimeout(reconnectTimeout); if (ws) ws.close(); };
    }
  }, [currentUser, screenAuto, isTabActive]);

  useEffect(() => {
    let optInterval;
    if (currentUser && isTabActive && activeNav === "CHAIN") {
        const fetchOptions = () => {
            fetch(`${API_URL}/options-data`)
            .then(res => res.json())
            .then(d => {
                if(d.options) {
                    setData(prev => prev ? { ...prev, options: d.options } : { options: d.options });
                }
            })
            .catch(e => console.log("Options Fetch Error:", e));
        };
        fetchOptions(); 
        optInterval = setInterval(fetchOptions, 15000); 
    }
    return () => clearInterval(optInterval);
  }, [currentUser, isTabActive, activeNav]);

  // 🔥 EXPIRY INITIAL LOAD LOGIC 🔥
  useEffect(() => {
    const coinData = data?.options?.[selectedCoin];
    if (coinData && coinData.expiries && coinData.expiries.length > 0) {
      const savedExpiry = data?.users?.[currentUser]?.selected_expiry?.[selectedCoin];
      if (savedExpiry && coinData.expiries.includes(savedExpiry)) {
          setSelectedExpiry(savedExpiry);
      } else {
          if (!selectedExpiry || !coinData.expiries.includes(selectedExpiry)) {
              setSelectedExpiry(coinData.expiries[0]);
          }
      }
    }
  }, [data?.options, selectedCoin, currentUser, data?.users]);

  // 🔥 EXPIRY DROP DOWN CHANGE HANDLER 🔥
  const handleExpiryChange = (coin, newExpiry) => {
    setSelectedExpiry(newExpiry);
    const currentSelected = data?.users?.[currentUser]?.selected_expiry || {};
    const updatedExpiries = { ...currentSelected, [coin]: newExpiry };
    
    // Update Memory immediately
    const newData = { ...data };
    if (newData.users && newData.users[currentUser]) {
        newData.users[currentUser].selected_expiry = updatedExpiries;
    }
    setData(newData);

    // Send to Python Engine DB
    fetch(`${API_URL}/update-config/${currentUser}`, {
        method: 'POST',
        headers: getAuthHeaders(),
        body: JSON.stringify({ data: { selected_expiry: updatedExpiries } })
    }).then(res => res.json()).then(r => {
        if(r.success) {
            toast.success(`📅 System will now execute trades in ${newExpiry} for ${coin}`);
        }
    });
  };

  useEffect(() => {
    if (messaging) {
      onMessage(messaging, (payload) => {
        toast.info(`🔔 ${payload.notification.title}: ${payload.notification.body}`);
      });
    }
  }, []);

  useEffect(() => {
    if (data?.users?.[currentUser] && !configForm.loaded) {
      const u = data.users[currentUser];
      const realKey = (u.api_key && !u.api_key.startsWith("gAAAA") && !u.api_key.includes("ENCRYPTED") && !u.api_key.includes("HIDDEN")) ? u.api_key : "";
      const realSecret = (u.api_secret && !u.api_secret.startsWith("gAAAA") && !u.api_secret.includes("ENCRYPTED") && !u.api_secret.includes("HIDDEN")) ? u.api_secret : "";
      const realGeminiKey = (u.gemini_api_key && !u.gemini_api_key.startsWith("gAAAA") && !u.gemini_api_key.includes("ENCRYPTED") && !u.gemini_api_key.includes("HIDDEN")) ? u.gemini_api_key : "";
      
      setConfigForm({ 
        api_key: realKey, api_secret: realSecret, gemini_api_key: realGeminiKey, risk_mode: u.risk_mode ?? false, risk_value: u.risk_value ?? 1000, 
        is_paper_trading: u.is_paper_trading ?? false,
        timeframe_mode: u.timeframe_mode || localStorage.getItem("quantum_timeframe") || '1m', 
        btc_qty: u.btc_qty ?? 4, eth_qty: u.eth_qty ?? 4, xaut_qty: u.xaut_qty ?? 4, 
        btc_opt_base_qty: u.btc_opt_base_qty ?? 1, btc_opt_avg_qty: u.btc_opt_avg_qty ?? 2, 
        eth_opt_base_qty: u.eth_opt_base_qty ?? 1, eth_opt_avg_qty: u.eth_opt_avg_qty ?? 2, 
        xaut_opt_base_qty: u.xaut_opt_base_qty ?? 1, xaut_opt_avg_qty: u.xaut_opt_avg_qty ?? 2, 
        telegram_chat_id: u.telegram_chat_id ?? "", fcm_token: u.fcm_token ?? "", loaded: true 
      });
    }
  }, [data, currentUser, configForm.loaded]);

  const toggleBrowserNotifications = async () => {
    if (configForm.fcm_token) {
      setConfigForm(prev => ({ ...prev, fcm_token: '' }));
      toast.info("🔕 Notifications Disabled! 'Save RMS Config' pe click karein.");
      return;
    }

    try {
      const permission = await Notification.requestPermission();
      if (permission === 'granted') {
        const token = await getToken(messaging, { vapidKey: import.meta.env.VITE_FIREBASE_VAPID_KEY });
        if (token) {
          setConfigForm(prev => ({ ...prev, fcm_token: token }));
          toast.success("✅ Browser Notifications Enabled! Don't forget to click 'Save Config'.");
        }
      } else {
        toast.error("Permission denied for Notifications.");
      }
    } catch (error) {
      toast.error("Error enabling notifications.");
      console.error(error);
    }
  };

  useEffect(() => {
    if (activeNav !== "CHAIN") return;
    const applyStickyHeaders = () => {
        const table = document.querySelector('.enhanced-option-chain table');
        if (!table) return;
        const rows = table.querySelectorAll('tr');
        let currentTop = 0;
        for (let i = 0; i < 4; i++) {
            if (rows[i]) {
                const cells = rows[i].children;
                const rowHeight = rows[i].getBoundingClientRect().height;
                if (rowHeight > 0) { 
                    for (let j = 0; j < cells.length; j++) {
                        cells[j].style.position = 'sticky';
                        cells[j].style.top = currentTop + 'px'; 
                        cells[j].style.zIndex = 1000 - i; 
                        cells[j].style.setProperty('background-color', 'var(--bg-card)', 'important');
                        cells[j].style.setProperty('border-bottom', '1px solid var(--border-main)', 'important');
                    }
                    currentTop += rowHeight;
                }
            }
        }
    };
    const t1 = setTimeout(applyStickyHeaders, 100);
    const t2 = setTimeout(applyStickyHeaders, 600); 
    return () => { clearTimeout(t1); clearTimeout(t2); }; 
  }, [data?.options?.[selectedCoin]?.html_data?.[selectedExpiry], activeNav, theme]);

  const lastSpokenLogRef = useRef(null);
  useEffect(() => {
    if (voiceEnabled && data?.logs && data.logs.length > 0) {
      const isOwner = currentUser && currentUser.toLowerCase() === "yunay";
      const fLogs = data.logs.filter(log => {
        const isString = typeof log === 'string';
        if (isString) return true;
        if (isOwner) return true;
        return log.user === currentUser || log.user === "ALL";
      });
      if (fLogs.length > 0) {
        const latestLog = fLogs[0];
        const msgText = typeof latestLog === 'string' ? latestLog : (latestLog.msg || "");
        const logId = typeof latestLog === 'string' ? latestLog : `${latestLog.timestamp}-${msgText}`;
        if (lastSpokenLogRef.current !== logId) {
          lastSpokenLogRef.current = logId;
          const textToSpeak = msgText.replace(/[^\w\s.,$|]/gi, '').trim(); 
          if ('speechSynthesis' in window) {
            const utterance = new SpeechSynthesisUtterance(textToSpeak);
            utterance.rate = 1.0;
            window.speechSynthesis.speak(utterance);
          }
        }
      }
    }
  }, [data?.logs, voiceEnabled, currentUser]);

  const lastHistorySpokenRef = useRef(null);
  const coinHistory = data?.options?.[selectedCoin]?.history || [];
  const latestHistoryStr = JSON.stringify(coinHistory[0] || {});

  useEffect(() => {
      if (voiceEnabled && coinHistory.length > 0) {
          if (lastHistorySpokenRef.current !== latestHistoryStr) {
              lastHistorySpokenRef.current = latestHistoryStr;
              const h = coinHistory[0];
              let speech = `${selectedCoin} Scenario is now ${h.scenario || ""}. `;
              if (h.shifted && h.shifted !== 'Stable' && h.shifted !== '-') {
                  speech += ` Attention! ${h.shifted}.`;
              }
              if ('speechSynthesis' in window) {
                  const utterance = new SpeechSynthesisUtterance(speech);
                  utterance.rate = 1.0; 
                  window.speechSynthesis.speak(utterance);
              }
          }
      }
  }, [latestHistoryStr, voiceEnabled, selectedCoin, coinHistory]);

  const toggleVoice = () => {
      setVoiceEnabled(!voiceEnabled);
      toast.info(!voiceEnabled ? "Voice alerts activated 🔊" : "Voice alerts muted 🔇");
  };
  
  const toggleScreenMode = () => setScreenAuto(!screenAuto);

  const saveConfigWithImmediateEffect = (newMode) => {
    const payload = { ...configForm, timeframe_mode: newMode };
    setConfigForm(payload); 
    localStorage.setItem("quantum_timeframe", newMode);

    if (payload.api_key === "ENCRYPTED_FOR_SECURITY" || payload.api_key === "HIDDEN_FOR_WS" || payload.api_key === "") delete payload.api_key;
    if (payload.api_secret === "ENCRYPTED_FOR_SECURITY" || payload.api_secret === "HIDDEN_FOR_WS" || payload.api_secret === "") delete payload.api_secret;
    if (payload.gemini_api_key === "ENCRYPTED_FOR_SECURITY" || payload.gemini_api_key === "HIDDEN_FOR_WS" || payload.gemini_api_key === "") delete payload.gemini_api_key;

    fetch(`${API_URL}/update-config/${currentUser}`, { method: 'POST', headers: getAuthHeaders(), body: JSON.stringify({ data: payload }) })
    .then(res => res.json()).then(r => { 
        if(r.success) { 
           toast.success(`✅ Switched to ${newMode.toUpperCase()} Mode!`); 
           fetchData(); 
        } 
    })
  };

  const saveConfig = () => {
    const payload = { ...configForm };
    if (payload.api_key === "ENCRYPTED_FOR_SECURITY" || payload.api_key === "HIDDEN_FOR_WS" || payload.api_key === "") delete payload.api_key;
    if (payload.api_secret === "ENCRYPTED_FOR_SECURITY" || payload.api_secret === "HIDDEN_FOR_WS" || payload.api_secret === "") delete payload.api_secret;
    if (payload.gemini_api_key === "ENCRYPTED_FOR_SECURITY" || payload.gemini_api_key === "HIDDEN_FOR_WS" || payload.gemini_api_key === "") delete payload.gemini_api_key;

    fetch(`${API_URL}/update-config/${currentUser}`, { 
      method: 'POST', 
      headers: getAuthHeaders(), 
      body: JSON.stringify({ data: payload }) 
    })
    .then(res => res.json()).then(r => { 
        if(r.success) { toast.success("✅ Configuration Saved Successfully!"); setConfigForm(p => ({...p, loaded: false})); fetchData(); } else { toast.error("Failed to save configuration."); }
    })
  };

  const handleClearCommission = (targetUser) => {
    fetch(`${API_URL}/clear-commission/${targetUser}`, { method: 'POST', headers: getAuthHeaders(true) })
    .then(res => res.json()).then(r => { if(r.success) { toast.success(`Bill cleared for ${targetUser}`); fetchData(); }});
  };

  const handleAuth = async (e) => {
    e.preventDefault(); setAuthMsg("⏳ Request sending...");
    const endpoint = authMode === "login" ? "login" : "register";
    try {
      const res = await fetch(`${API_URL}/${endpoint}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...authForm, username: authForm.username.trim() }) });
      const resData = await res.json();
      if (resData.success) {
        if (authMode === "login") { 
          localStorage.setItem("quantum_user", authForm.username.trim()); 
          localStorage.setItem("quantum_token", resData.token); 
          setCurrentUser(authForm.username.trim()); 
          toast.success("Welcome back!"); setAuthMsg(""); 
        } else { setAuthMsg("✅ " + resData.msg); setAuthMode("login"); }
      } else { setAuthMsg("❌ " + resData.msg); }
    } catch (err) { setAuthMsg("❌ ERROR: Connection blocked!"); }
  };

  const handleLogout = () => { localStorage.clear(); setCurrentUser(null); setData(null); setConfigForm({...configForm, loaded: false}); toast.info("Logged out successfully"); };

  const handleKillSwitch = () => { toast.error("💥 KILL SWITCH ACTIVATED!"); fetch(`${API_URL}/kill-switch/${currentUser}`, { method: 'POST', headers: getAuthHeaders() }); };

  const handleDeleteUser = (targetUser) => {
    if (targetUser.toLowerCase() === 'yunay') { toast.error("Owner account cannot be deleted!"); return; }
    if (window.confirm(`Are you sure you want to permanently delete client: ${targetUser}?`)) {
        fetch(`${API_URL}/delete-user/${targetUser}`, { method: 'POST', headers: getAuthHeaders(true) })
        .then(res => res.json())
        .then(resData => {
            if (resData.success) { toast.success(`Client ${targetUser} deleted successfully!`); fetchData(); } else { toast.error("Failed to delete user."); }
        }).catch(err => { toast.error("Error connecting to server!"); console.error(err); });
    }
  };

  const myData = data?.users?.[currentUser] || {};
  const isOwner = currentUser?.toLowerCase() === "yunay";
  const userPlan = (myData.subscription_plan || "FREE").toUpperCase();
  const userExpiry = myData.subscription_expiry || "Lifetime / No Expiry";
  const userApproved = myData.trade_allow ?? true;

  const getAllActiveTrades = () => {
    let allTrades = [];
    if (!data || !data.active_trades) return allTrades;
    
    Object.keys(data.active_trades).forEach(sym => {
        const userTrades = data.active_trades[sym][currentUser];
        if (userTrades && Array.isArray(userTrades)) {
            userTrades.forEach(trade => {
                const tradeIsPaper = trade.is_paper !== undefined ? trade.is_paper : (myData.is_paper_trading || false);
                allTrades.push({ symbol: sym, ...trade, is_paper: tradeIsPaper });
            });
        }
    });
    
    return allTrades;
  };
  const activeUserTrades = getAllActiveTrades();

  if (!currentUser) return <AuthScreen theme={theme} authMode={authMode} setAuthMode={setAuthMode} authForm={authForm} setAuthForm={setAuthForm} handleAuth={handleAuth} authMsg={authMsg} />;
  
  if (!data || !data.users || !data.users[currentUser]) {
      return (
        <div className={`theme-${theme}`} style={{backgroundColor: 'var(--bg-main)', color: 'var(--text-title)', height: '100vh', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center'}}>
          <h2>⏳ Initializing Matrix Connection...</h2>
          <button onClick={handleLogout} style={{ marginTop: '20px', padding: '14px 28px', backgroundColor: '#ef4444', color: 'white', border: 'none', borderRadius: '6px', cursor: 'pointer', fontWeight: 'bold' }}>💥 HARD RESET</button>
        </div>
      );
  }

  const getDynamicStratLabel = (stratKey, originalLabel) => {
    const upperKey = (stratKey || "").toUpperCase();
    const upperLabel = (originalLabel || "").toUpperCase();
    
    const isTargetStrat = upperKey.includes("2-STAR") || upperKey.includes("5-STAR") || upperLabel.includes("2-STAR") || upperLabel.includes("5-STAR");
    
    if (isTargetStrat) {
        let cleanLabel = originalLabel.replace(/\s*\([^)]*\)\s*/g, '');
        if (configForm.timeframe_mode === '3m') {
            return `${cleanLabel} (3m/15m/1H)`;
        } else {
            return `${cleanLabel} (1m/5m/15m)`;
        }
    }
    return originalLabel;
  };

  const isMainStratLocked = (stratKey) => {
      if (isOwner) return false;
      if (!userApproved) return true;
      const isTest = stratKey.includes("BS-") || stratKey.includes("TEST BUY") || stratKey.includes("TEST SELL") || stratKey.includes("OPTION SELLING");
      if (isTest) return false; 
      if (userPlan === "PRO" || userPlan === "ADVANCED" || userPlan.includes("VIP") || userPlan === "COMMISSION") return false;
      return true;
  };

  const isScenarioStratLocked = (stratKey) => {
      if (isOwner) return false;
      if (!userApproved) return true;
      if (stratKey === "TEST D1 CALL" || stratKey === "TEST D1 PUT") return false;
      if (userPlan === "ADVANCED" || userPlan.includes("VIP") || userPlan === "COMMISSION") return false;
      return true;
  };

  const handleStrategyToggle = (key, isChecked) => {
    const isScenario = key.includes("SCENARIO");
    const isTest = key.includes("BS-") || key.includes("TEST BUY") || key.includes("TEST SELL") || key.includes("TEST D1") || key.includes("OPTION SELLING");

    if (!isOwner) {
        if (!userApproved) { toast.warning("🔒 Your trading is blocked by the owner."); return; }
        if (isScenario && userPlan !== "ADVANCED" && !userPlan.includes("VIP") && userPlan !== "COMMISSION") { setShowUpgradeModal(true); return; }
        if (!isTest && !isScenario && userPlan !== "PRO" && userPlan !== "ADVANCED" && !userPlan.includes("VIP") && userPlan !== "COMMISSION") { setShowUpgradeModal(true); return; }
    }

    const updatedSwitches = { ...(myData.strategy_switches || {}), [key]: isChecked };
    const newData = { ...data }; 
    if(newData.users && newData.users[currentUser]) newData.users[currentUser].strategy_switches = updatedSwitches;
    setData(newData); 
    fetch(`${API_URL}/update-strategies/${currentUser}`, { method: 'POST', headers: getAuthHeaders(), body: JSON.stringify({ data: updatedSwitches }) });
  };

  const handleSymbolToggle = (sym, isChecked) => {
    const updatedSymbols = { ...(myData.symbol_switches || {}), [sym]: isChecked };
    const newData = { ...data }; 
    if(newData.users && newData.users[currentUser]) newData.users[currentUser].symbol_switches = updatedSymbols;
    setData(newData); 
    fetch(`${API_URL}/update-symbols/${currentUser}`, { method: 'POST', headers: getAuthHeaders(), body: JSON.stringify({ data: updatedSymbols }) });
  };

  const handleClientTradeAllowToggle = (targetUser, isChecked) => {
    const updatedUsers = { ...data.users };
    if (updatedUsers[targetUser]) updatedUsers[targetUser].trade_allow = isChecked;
    setData({ ...data, users: updatedUsers });
    fetch(`${API_URL}/update-client-status/${targetUser}`, { method: 'POST', headers: getAuthHeaders(true), body: JSON.stringify({ trade_allow: isChecked }) }).catch(e => console.log(e));
  };

  const handleClientPlanToggle = (targetUser, plan) => {
    const updatedUsers = { ...data.users };
    if (updatedUsers[targetUser]) {
      updatedUsers[targetUser].subscription_plan = plan;
      setData({ ...data, users: updatedUsers });
      fetch(`${API_URL}/update-client-plan/${targetUser}`, { method: 'POST', headers: getAuthHeaders(true), body: JSON.stringify({ subscription_plan: plan }) }).catch(e => console.log(e));
    }
  };

  const handleEngineToggle = () => {
    fetch(`${API_URL}/toggle-engine/${currentUser}`, { method: 'POST', headers: getAuthHeaders() }).then(res => res.json()).then(resData => {
          if (!resData.success) toast.error(resData.msg); else toast.success("Engine state toggled!"); fetchData();
      });
  };

  const maxLogs = isOwner ? 25 : 12;

  const filteredLogs = (data?.logs || []).filter(log => {
    const isString = typeof log === 'string';
    if (isString) return true;
    if (isOwner && log.user === "backtest_bot") return false; 
    if (isOwner) return true;
    return log.user === currentUser || log.user === "ALL";
  }).slice(0, maxLogs);

  const isKeySaved = myData.api_key && myData.api_key.length > 10;
  const getBlinkClass = (msg) => {
    const m = (msg || "").toLowerCase();
    if (m.includes('stop loss hit') || m.includes('0 qty detected') || m.includes('error') || m.includes('failed')) return 'log-box-red blink';
    if (m.includes('target') || m.includes('profit') || m.includes('booked') || m.includes('order filled')) return 'log-box-green blink';
    if (m.includes('global signal detected') || m.includes('trail sl') || m.includes('sl trailed')) return 'log-box-blue blink';
    if (m.includes('pending order') || m.includes('verifying')) return 'log-box-yellow blink';
    return 'log-box-default';
  };

  const customScenarios = [
    { key: "SCENARIO_1", label: "1. Natural (Neutral)", color: "#38bdf8" },
    { key: "SCENARIO_2", label: "2. Slight Bearish", color: "#ef4444" },
    { key: "SCENARIO_3", label: "3. Slight Bullish", color: "#10b981" },
    { key: "SCENARIO_4", label: "4. Bull Run", color: "#00e676" },
    { key: "SCENARIO_5", label: "5. Blood Bath", color: "#d50000" },
    { key: "SCENARIO_6", label: "6. Both Side Risky", color: "#f59e0b" },
    { key: "TEST D1 CALL", label: "7. TEST D1 CALL (PE Buy)", color: "#3b82f6" },
    { key: "TEST D1 PUT", label: "8. TEST D1 PUT (CE Buy)", color: "#3b82f6" }
  ];

  const optionSellingScenarios = [
    { key: "OPTION SELLING CE", label: "10. OPT SELLING CE (D1 Call)", color: "#ef4444" },
    { key: "OPTION SELLING PE", label: "11. OPT SELLING PE (D1 Put)", color: "#10b981" }
  ];

  let ceChartSymbol = null; let peChartSymbol = null;
  const currentChainData = data?.options?.[selectedCoin]?.chain_data?.[selectedExpiry];
  if (currentChainData && currentChainData.length > 0) {
      const revChain = [...currentChainData].reverse();
      const ceTarget = revChain.find(item => item.ce_delta >= 0.59 && item.ce_symbol);
      if (ceTarget) ceChartSymbol = ceTarget.ce_symbol;
      const peTarget = currentChainData.find(item => Math.abs(item.pe_delta) >= 0.59 && item.pe_symbol);
      if (peTarget) peChartSymbol = peTarget.pe_symbol;
  }
  const liveSpotPrice = data?.tickers?.[`${selectedCoin}USD`]?.ltp || 0;
  
  const getUserSetup = (sym) => {
    const globalSetup = data?.setups?.[sym] || { live_pnl: 0, status: 'WAITING', entry: '-', sl: '-', t1: '-', t2: '-' };
    let gStatus = globalSetup.status || "";
    if (!gStatus.includes(sym) && gStatus !== 'WAITING') { gStatus = gStatus.endsWith("**") ? gStatus.replace(/\*\*$/, ` ON ${sym}**`) : `${gStatus} ON ${sym}`; }
    if (gStatus === 'WAITING') gStatus = `WAITING FOR ${sym}`;
    if (isOwner) return { ...globalSetup, status: gStatus }; 
    const userTrades = data?.active_trades?.[sym]?.[currentUser] || [];
    const triggeredTrades = userTrades.filter(t => t.is_triggered);
    if (userTrades.length > 0) {
      const activeTrade = userTrades[userTrades.length - 1]; const isLive = activeTrade.is_triggered; 
      const livePnl = triggeredTrades.reduce((sum, t) => sum + (t.live_pnl || 0), 0);
      return { 
        live_pnl: isLive ? livePnl : 0.0, status: isLive ? `🟢 LIVE (${activeTrade.strategy} ON ${sym})` : `⏳ PENDING (${activeTrade.strategy} ON ${sym})`, 
        entry: activeTrade.entry_price ? `$${activeTrade.entry_price}` : '-', sl: activeTrade.sl ? `$${activeTrade.sl}` : '-', 
        t1: activeTrade.targets?.[1] ? `$${activeTrade.targets[1]}` : '-', t2: activeTrade.targets?.[2] ? `$${activeTrade.targets[2]}` : '-' 
      };
    }
    return { ...globalSetup, live_pnl: 0.0, entry: '-', sl: '-', t1: '-', t2: '-', status: gStatus }; 
  };
  const selectedSpotSetup = getUserSetup(`${selectedCoin}USD`);

  return (
    <div className={`theme-${theme}`} style={{ backgroundColor: 'var(--bg-main)', color: 'var(--text-main)', minHeight: '100vh', padding: '15px', paddingBottom: '140px', overflowX: 'hidden' }}>
      <div style={{ backgroundColor: 'var(--bg-card)', border: '2px solid var(--border-main)', padding: '18px 24px', borderRadius: '10px', marginBottom: '20px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
        
        <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
            <h2 className="blinking-title" style={{ margin: '0' }}>🦅 YUNAY CRYPTO AI AGENT <span style={{ height: '14px', width: '14px', borderRadius: '50%', backgroundColor: wsConnected ? '#10b981' : '#ef4444', display: 'inline-block', boxShadow: wsConnected ? '0 0 10px #10b981' : '0 0 10px #ef4444' }}></span></h2>
          </div>
          <div style={{ color: 'var(--text-title)', fontSize: '16px', marginTop: '2px' }}>
            Welcome, {currentUser?.toUpperCase()}
            {activeNav === "SETTINGS" && (
                <> | IP: <span style={{color: '#10b981'}}>{serverIp}</span></>
            )}
          </div>
          
          {!isOwner && activeNav === "SETTINGS" && (
            <div style={{ color: '#fff', fontSize: '15px', marginTop: '4px', backgroundColor: 'rgba(255,255,255,0.1)', padding: '6px 12px', borderRadius: '6px', display: 'inline-block', width: 'fit-content' }}>
              🏆 Plan: <span style={{color: '#f59e0b', fontWeight: 'bold'}}>{userPlan}</span> &nbsp;|&nbsp; ⏳ Expiry: <span style={{color: '#ef4444', fontWeight: 'bold'}}>{userExpiry}</span>
              {userPlan === "COMMISSION" && ( <span style={{ marginLeft: '10px', borderLeft: '1px solid #fff', paddingLeft: '10px' }}>💸 Dues: <span style={{color: '#ef4444', fontWeight: 'bold'}}>${Number(myData.pending_commission || 0).toFixed(2)}</span></span> )}
            </div>
          )}
        </div>
        
        {activeNav === "SETTINGS" && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', alignItems: 'flex-end' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                <TerminalClock />
                <button onClick={toggleTheme} style={{ padding: '8px 14px', background: 'var(--bg-button)', color: 'var(--text-title)', border: '1px solid var(--text-title)', borderRadius: '6px', cursor: 'pointer', fontSize: '14px' }}>{theme === 'dark' ? '☀️ LGT' : '🌙 DRK'}</button>
                <button onClick={toggleScreenMode} style={{ padding: '8px 14px', background: 'var(--bg-button)', color: '#f59e0b', border: '1px solid #f59e0b', borderRadius: '6px', cursor: 'pointer', fontSize: '14px' }}>{screenAuto ? '🌙 AUT' : '🖥️ MAN'}</button>
                <button onClick={toggleVoice} style={{ padding: '8px 14px', backgroundColor: voiceEnabled ? '#10b981' : 'var(--bg-button)', color: voiceEnabled ? 'black' : '#ef4444', border: `1px solid ${voiceEnabled ? '#10b981' : '#ef4444'}`, borderRadius: '6px', cursor: 'pointer', fontSize: '14px' }}>{voiceEnabled ? '🔊 ON' : '🔇 OFF'}</button>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                {!isOwner && userPlan !== "ADVANCED" && !userPlan.includes("VIP") && userPlan !== "COMMISSION" && (
                    <button onClick={() => setShowUpgradeModal(true)} style={{ padding: '8px 14px', backgroundColor: '#3b82f6', color: 'white', border: '1px solid #3b82f6', borderRadius: '6px', cursor: 'pointer', fontSize: '14px', fontWeight: 'bold', animation: 'pulse 1.5s infinite' }}>🚀 UPGRADE</button>
                )}
                <button onClick={handleLogout} style={{ padding: '8px 14px', backgroundColor: '#ef4444', color: 'white', border: '1px solid #ef4444', borderRadius: '6px', cursor: 'pointer', fontSize: '14px', fontWeight: 'bold' }}>🚪 LOGOUT</button>
                <span className="blinking-title" style={{ fontSize: '20px', marginLeft: '5px' }}>🕉️ 🔱</span>
              </div>
            </div>
        )}
      </div>

      {activeNav === "OWNER_PANEL" && isOwner && data?.users && (
        <div style={{ backgroundColor: 'var(--bg-card)', border: '2px solid #3b82f6', padding: '20px', borderRadius: '8px', marginBottom: '20px', overflowX: 'auto', boxShadow: 'inset 0 0 10px rgba(59, 130, 246, 0.2)' }}>
          <div style={{ color: '#38bdf8', fontSize: '18px', borderBottom: '1px dashed var(--border-main)', paddingBottom: '8px', marginBottom: '16px', fontWeight: 'bold' }}>📊 REAL-TIME CLIENT MATRIX & RISK CONTROLLER</div>
          <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '15px', minWidth: '950px' }}>
            <thead>
              <tr style={{ color: '#38bdf8', borderBottom: '1px solid var(--border-main)' }}>
                <th style={{ padding: '12px 8px' }}>S.NO</th><th style={{ padding: '12px 8px' }}>CLIENT NAME</th><th style={{ padding: '12px 8px' }}>PLAN</th><th style={{ padding: '12px 8px' }}>EXPIRY DATE</th><th style={{ padding: '12px 8px' }}>ENGINE STATUS</th>
                <th style={{ padding: '12px 8px' }}>LOT SIZING</th><th style={{ padding: '12px 8px' }}>TOTAL P&L</th><th style={{ padding: '12px 8px' }}>PENDING DUES</th><th style={{ padding: '12px 8px' }}>TRADE ALLOW</th><th style={{ padding: '12px 8px' }}>ACTION</th>
              </tr>
            </thead>
            <tbody>
              {Object.keys(data.users).sort((a, b) => { if (a.toLowerCase() === "yunay") return -1; if (b.toLowerCase() === "yunay") return 1; return a.localeCompare(b); }).map((uKey, index) => {
                const uVal = data.users[uKey]; const isUserOwner = uKey.toLowerCase() === "yunay"; const planName = (uVal.subscription_plan || "FREE").toUpperCase();
                return (
                  <tr key={uKey} style={{ borderBottom: '1px solid var(--border-main)', backgroundColor: isUserOwner ? 'rgba(245, 158, 11, 0.1)' : 'transparent' }}>
                    <td style={{ padding: '12px 8px', color: '#f59e0b', fontWeight: 'bold' }}>{index + 1}</td>
                    <td style={{ padding: '12px 8px', color: 'var(--text-white)', fontWeight: 'bold' }}>{uKey}</td>
                    <td style={{ padding: '12px 8px' }}>
                      {isUserOwner ? ( <span style={{ padding: '4px 12px', background: '#f59e0b', color: 'black', borderRadius: '4px', fontSize: '13px', fontWeight: '900' }}>👑 OWNER</span> ) : (
                        <div style={{ display: 'flex', gap: '6px' }}>
                          <button onClick={() => handleClientPlanToggle(uKey, 'FREE')} style={{ padding: '4px 8px', background: planName === 'FREE' ? '#10b981' : 'transparent', color: planName === 'FREE' ? 'black' : '#10b981', border: '1px solid #10b981', borderRadius: '4px', fontSize: '12px', fontWeight: 'bold', cursor: 'pointer' }}>FREE</button>
                          <button onClick={() => handleClientPlanToggle(uKey, 'PRO')} style={{ padding: '4px 8px', background: planName === 'PRO' ? '#3b82f6' : 'transparent', color: planName === 'PRO' ? 'white' : '#3b82f6', border: '1px solid #3b82f6', borderRadius: '4px', fontSize: '12px', fontWeight: 'bold', cursor: 'pointer' }}>PRO</button>
                          <button onClick={() => handleClientPlanToggle(uKey, 'ADVANCED')} style={{ padding: '4px 8px', background: planName === 'ADVANCED' ? '#ef4444' : 'transparent', color: planName === 'ADVANCED' ? 'white' : '#ef4444', border: '1px solid #ef4444', borderRadius: '4px', fontSize: '12px', fontWeight: 'bold', cursor: 'pointer' }}>₹2499/M</button>
                          <button onClick={() => handleClientPlanToggle(uKey, 'COMMISSION')} style={{ padding: '4px 8px', background: planName === 'COMMISSION' ? '#a855f7' : 'transparent', color: planName === 'COMMISSION' ? 'white' : '#a855f7', border: '1px solid #a855f7', borderRadius: '4px', fontSize: '12px', fontWeight: 'bold', cursor: 'pointer' }}>20% COMM</button>
                        </div>
                      )}
                    </td>
                    <td style={{ padding: '12px 8px', color: '#f59e0b', fontSize: '14px', fontWeight: 'bold' }}>{uVal.subscription_expiry || '-'}</td>
                    <td style={{ padding: '12px 8px', color: uVal.is_running ? '#10b981' : '#ef4444' }}>{uVal.is_running ? '● RUNNING' : '● PAUSED'}</td>
                    <td style={{ padding: '12px 8px', color: '#38bdf8' }}>{uVal.risk_mode ? 'AUTO RISK' : `${uVal.btc_qty || 4} BTC`}</td>
                    <td style={{ padding: '12px 8px', color: '#10b981' }}>Real: ${Number(uVal.total_realized_pnl || 0).toFixed(2)}<br/><span style={{color: '#f59e0b', fontSize: '12px'}}>Paper: ${Number(uVal.paper_realized_pnl || 0).toFixed(2)}</span></td>
                    <td style={{ padding: '12px 8px', color: '#ef4444', fontWeight: 'bold' }}>${Number(uVal.pending_commission || 0).toFixed(2)}
                      {uVal.pending_commission > 0 && ( <button onClick={() => handleClearCommission(uKey)} style={{ marginLeft: '10px', background: '#10b981', color: 'black', border: 'none', borderRadius: '4px', fontSize: '12px', padding: '4px 8px', cursor: 'pointer' }}>PAID</button> )}
                    </td>
                    <td style={{ padding: '12px 8px' }}><div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}><ToggleSwitch checked={uVal.trade_allow ?? true} onChange={(e) => handleClientTradeAllowToggle(uKey, e.target.checked)} /><span style={{ fontSize: '13px', color: uVal.trade_allow ?? true ? '#10b981' : '#ef4444' }}>{uVal.trade_allow ?? true ? 'APPROVED' : 'BLOCKED'}</span></div></td>
                    <td style={{ padding: '12px 8px' }}><button onClick={() => handleDeleteUser(uKey)} style={{ background: 'transparent', border: '1px solid #ef4444', color: '#ef4444', padding: '4px 10px', borderRadius: '4px', cursor: 'pointer' }}>❌</button></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* POSITIONS TAB */}
      {activeNav === "POSITIONS" && (
        <div style={{ backgroundColor: 'var(--bg-card)', border: '2px solid #3b82f6', padding: '20px', borderRadius: '8px', marginBottom: '20px', boxShadow: 'inset 0 0 15px rgba(59, 130, 246, 0.15)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px dashed #3b82f6', paddingBottom: '12px', marginBottom: '16px' }}>
             <h3 style={{ color: '#38bdf8', margin: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>🟢 LIVE & PENDING POSITIONS</h3>
          </div>
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '14px', minWidth: '850px' }}>
               <thead>
                 <tr style={{ color: '#38bdf8', borderBottom: '1px solid var(--border-main)' }}>
                   <th style={{ padding: '10px' }}>SYMBOL</th>
                   <th style={{ padding: '10px' }}>MODE</th>
                   <th style={{ padding: '10px' }}>STRATEGY</th>
                   <th style={{ padding: '10px' }}>STATUS</th>
                   <th style={{ padding: '10px' }}>SIDE</th>
                   <th style={{ padding: '10px' }}>QTY</th>
                   <th style={{ padding: '10px' }}>ENTRY</th>
                   <th style={{ padding: '10px' }}>SL / TP1</th>
                   <th style={{ padding: '10px' }}>PnL</th>
                 </tr>
               </thead>
               <tbody>
                 {activeUserTrades.length > 0 ? activeUserTrades.map((t, i) => (
                   <tr key={i} style={{ borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
                     <td style={{ padding: '12px 10px', color: '#10b981', fontWeight: 'bold', fontSize: '15px' }}>{t.symbol}</td>
                     <td style={{ padding: '12px 10px' }}>
                        {t.is_paper 
                           ? <span style={{color: '#000', fontWeight:'900', background:'#f59e0b', padding:'4px 8px', borderRadius:'4px', fontSize: '12px'}}>🧪 PAPER</span> 
                           : <span style={{color: '#fff', fontWeight:'900', background:'#3b82f6', padding:'4px 8px', borderRadius:'4px', fontSize: '12px'}}>⚡ REAL</span>}
                     </td>
                     <td style={{ padding: '12px 10px', color: 'var(--text-white)', fontWeight: 'bold' }}>{t.strategy || '-'}</td>
                     <td style={{ padding: '12px 10px' }}>
                        {t.is_triggered 
                           ? <span style={{color: '#000', fontWeight:'900', background:'#10b981', padding:'4px 8px', borderRadius:'4px', fontSize: '12px'}}>LIVE</span> 
                           : <span style={{color: '#000', fontWeight:'900', background:'#f59e0b', padding:'4px 8px', borderRadius:'4px', fontSize: '12px'}}>PENDING</span>}
                     </td>
                     <td style={{ padding: '12px 10px', color: (t.side||"").toLowerCase() === 'buy' ? '#10b981' : '#ef4444', fontWeight: 'bold', fontSize: '16px' }}>{(t.side||"-").toUpperCase()}</td>
                     <td style={{ padding: '12px 10px', color: '#f59e0b', fontWeight: 'bold', fontSize: '15px' }}>{t.qty || '-'}</td>
                     <td style={{ padding: '12px 10px', color: 'var(--text-white)', fontWeight: 'bold' }}>${Number(t.entry_price || t.entry || 0).toFixed(2)}</td>
                     <td style={{ padding: '12px 10px', color: 'var(--text-main)', fontSize: '13px', lineHeight: '1.4' }}>
                        <span style={{color:'#ef4444'}}>SL: ${Number(t.sl || 0).toFixed(2)}</span><br/>
                        <span style={{color:'#3b82f6'}}>TP: ${Number(t.targets?.[1] || 0).toFixed(2)}</span>
                     </td>
                     <td style={{ padding: '12px 10px', color: (t.live_pnl >= 0) ? '#10b981' : '#ef4444', fontWeight: '900', fontSize: '18px' }}>
                        ${Number(t.live_pnl || 0).toFixed(2)}
                     </td>
                   </tr>
                 )) : <tr><td colSpan="9" style={{ padding: '30px', textAlign: 'center', color: 'var(--text-main)', fontSize: '15px' }}>⏳ No active or pending trades... System is scanning!</td></tr>}
               </tbody>
            </table>
          </div>
        </div>
      )}

      {activeNav === "DASHBOARD" && (
        <div style={{ width: '100%' }}>
          {myData.is_paper_trading && ( <div style={{ backgroundColor: '#f59e0b', color: 'black', padding: '12px', borderRadius: '8px', marginBottom: '20px', fontWeight: '900', fontSize: '18px', textAlign: 'center', boxShadow: '0 0 15px rgba(245, 158, 11, 0.4)' }}>🧪 PAPER TRADING MODE ACTIVE - NO REAL MONEY INVOLVED</div> )}

          <div style={{ backgroundColor: 'var(--bg-main)', border: '2px solid var(--border-main)', padding: '20px', borderRadius: '8px', marginBottom: '20px' }}>
            <div style={{ color: 'var(--text-main)', fontSize: '18px', borderBottom: '1px dashed var(--border-main)', paddingBottom: '8px', marginBottom: '16px' }}>🎛️ YOUR PERSONAL ENGINE CONTROLS</div>
            <div style={{ fontSize: '20px', marginBottom: '16px', color: 'var(--text-white)' }}>STATUS: <span style={{ color: myData.is_running ? '#10b981' : '#ef4444' }}>{myData.is_running ? 'ACTIVE (RUNNING)' : 'DEACTIVATED'}</span></div>
            <button onClick={handleEngineToggle} style={{ width: '100%', padding: '14px', backgroundColor: 'transparent', border: `2px solid ${myData.is_running ? '#ef4444' : '#10b981'}`, color: myData.is_running ? '#ef4444' : '#10b981', borderRadius: '8px', cursor: 'pointer', marginBottom: '20px' }}>{myData.is_running ? '🔴 STOP MY SCANNER' : '🟢 START MY SCANNER'}</button>
            <div style={{ color: 'var(--text-main)', fontSize: '16px', marginBottom: '12px' }}>MY SYMBOL ALLOW LIST:</div>
            {['BTCUSD', 'ETHUSD', 'XAUTUSD'].map(sym => {
              const currentLtp = data?.tickers?.[sym]?.ltp || 0;
              return (
                <div key={sym} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '10px', backgroundColor: 'var(--bg-input)', padding: '8px 12px', borderRadius: '6px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}><ToggleSwitch checked={myData.symbol_switches?.[sym] ?? true} onChange={(e) => handleSymbolToggle(sym, e.target.checked)} /><span style={{ fontSize: '18px' }}>{sym}</span></div>
                  <SymbolPriceTicker price={currentLtp} />
                </div>
              );
            })}
            <button onClick={handleKillSwitch} style={{ width: '100%', padding: '14px', background: 'transparent', border: '2px solid #f59e0b', color: '#f59e0b', borderRadius: '8px', cursor: 'pointer', marginTop: '16px' }}>💥 MY KILL SWITCH</button>
          </div>

          <div style={{ flex: 1.5, backgroundColor: 'var(--bg-main)', border: '2px solid var(--border-main)', padding: '20px', borderRadius: '8px', minWidth: '350px', marginBottom: '20px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px dashed var(--border-main)', paddingBottom: '8px', marginBottom: '16px' }}>
              <span style={{ color: 'var(--text-main)', fontSize: '18px', fontWeight: 'bold' }}>⚙️ TECHNICAL MARKET SCENARIO BUY SELL ANALYSIS</span>
              <span style={{ fontSize: '13px', color: '#38bdf8', fontWeight: 'bold' }}>{configForm.timeframe_mode === '3m' ? 'INTRADAY MODE' : 'SCALPING MODE'}</span>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px' }}>
              {strategyUIList.slice(0, 8).map((strat) => {
                const locked = isMainStratLocked(strat.key);
                return (
                  <div key={strat.key} style={{ display: 'flex', alignItems: 'center', gap: '12px', opacity: locked ? 0.4 : 1 }}>
                    <ToggleSwitch checked={myData.strategy_switches?.[strat.key] ?? false} onChange={(e) => handleStrategyToggle(strat.key, e.target.checked)} disabled={locked} />
                    <span style={{ color: strat.color, fontSize: '17px' }}>
                       {getDynamicStratLabel(strat.key, strat.label)} {locked ? '🔒' : ''}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>

          <div style={{ backgroundColor: 'var(--bg-main)', border: '2px solid #10b981', padding: '20px', borderRadius: '8px', marginBottom: '20px', boxShadow: 'inset 0 0 10px rgba(16, 185, 129, 0.2)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px dashed #10b981', paddingBottom: '8px', marginBottom: '16px' }}>
                <span style={{ color: '#10b981', fontSize: '18px', fontWeight: '900', letterSpacing: '0.5px' }}>📊 OPTION CHAIN SCENARIO BUY SELL ANALYSIS</span>
                {userPlan !== "ADVANCED" && !userPlan.includes("VIP") && userPlan !== "COMMISSION" && !isOwner && <span style={{ fontSize: '13px', color: '#ef4444', fontWeight: 'bold' }}>🔒 LOCKED (Requires ₹2499/M Advanced Plan)</span>}
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '16px' }}>
                {customScenarios.map((strat) => {
                  const locked = isScenarioStratLocked(strat.key);
                  return (
                    <div key={strat.key} style={{ display: 'flex', alignItems: 'center', gap: '12px', opacity: locked ? 0.4 : 1 }}>
                      <ToggleSwitch checked={myData.strategy_switches?.[strat.key] ?? false} onChange={(e) => handleStrategyToggle(strat.key, e.target.checked)} disabled={locked} />
                      <span style={{ color: strat.color, fontSize: '16px', fontWeight: 'bold' }}>{strat.label} {locked ? '🔒' : ''}</span>
                    </div>
                  );
                })}
              </div>
          </div>

          <div style={{ backgroundColor: 'var(--bg-main)', border: '2px solid #f59e0b', padding: '20px', borderRadius: '8px', marginBottom: '20px', boxShadow: 'inset 0 0 10px rgba(245, 158, 11, 0.2)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px dashed #f59e0b', paddingBottom: '8px', marginBottom: '16px' }}>
                <span style={{ color: '#f59e0b', fontSize: '18px', fontWeight: '900', letterSpacing: '0.5px' }}>📉 OPTION SELLING STRATEGY</span>
                {userPlan !== "ADVANCED" && !userPlan.includes("VIP") && userPlan !== "COMMISSION" && !isOwner && <span style={{ fontSize: '13px', color: '#ef4444', fontWeight: 'bold' }}>🔒 LOCKED (Requires ₹2499/M Advanced Plan)</span>}
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '16px' }}>
                {optionSellingScenarios.map((strat) => {
                  const locked = isScenarioStratLocked(strat.key);
                  return (
                    <div key={strat.key} style={{ display: 'flex', alignItems: 'center', gap: '12px', opacity: locked ? 0.4 : 1 }}>
                      <ToggleSwitch checked={myData.strategy_switches?.[strat.key] ?? false} onChange={(e) => handleStrategyToggle(strat.key, e.target.checked)} disabled={locked} />
                      <span style={{ color: strat.color, fontSize: '16px', fontWeight: 'bold' }}>{strat.label} {locked ? '🔒' : ''}</span>
                    </div>
                  );
                })}
              </div>
          </div>

          {/* AI OUTLOOK BADGE */}
          {data?.ai_sentiment && (
            <div 
              onClick={() => setShowAIModal(true)}
              style={{
                marginTop: '10px',
                marginBottom: '20px',
                padding: '12px 18px',
                backgroundColor: 'rgba(56, 189, 248, 0.1)',
                border: '1px solid #38bdf8',
                borderRadius: '8px',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                fontSize: '16px',
                fontWeight: 'bold',
                cursor: 'pointer',
                boxShadow: '0 0 10px rgba(56, 189, 248, 0.2)'
            }}>
              <span style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                🧠 YUNAY AI AGENT OUTLOOK:
              </span>
              <div style={{ display: 'flex', alignItems: 'center', gap: '15px' }}>
                <span style={{
                  color: data.ai_sentiment.outlook === 'BULLISH' ? '#10b981' : (data.ai_sentiment.outlook === 'BEARISH' ? '#ef4444' : '#f59e0b')
                }}>
                  {data.ai_sentiment.outlook} (Score: {data.ai_sentiment.score > 0 ? `+${data.ai_sentiment.score}` : data.ai_sentiment.score})
                </span>
                <span style={{ fontSize: '12px', color: '#38bdf8', backgroundColor: '#0d131f', padding: '4px 8px', borderRadius: '4px' }}>CLICK FOR REASONING 👆</span>
              </div>
            </div>
          )}

          <div style={{ backgroundColor: 'var(--bg-card)', border: '2px solid var(--border-main)', padding: '20px', borderRadius: '8px' }}>
            <h3 style={{ color: 'var(--text-title)', marginTop: 0, borderBottom: '1px dashed var(--border-main)', paddingBottom: '12px' }}>📡 TERMINAL SIGNALS & LOGS</h3>
            <div style={{ backgroundColor: 'var(--log-bg)', border: '1px solid var(--border-main)', padding: '16px', borderRadius: '8px', height: '600px', overflowY: 'auto' }}>
              {filteredLogs.map((log, i) => {
                const isString = typeof log === 'string'; const msgText = isString ? log : (log.msg || ""); const blinkClass = getBlinkClass(msgText); 
                return (
                  <div key={i} style={{ marginBottom: '10px' }} className={blinkClass}>
                    {!isString && log.timestamp && <span style={{ opacity: 0.75, marginRight: '10px' }}>[{log.timestamp}]</span>}
                    <span>{msgText}</span>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {activeNav === "CHAIN" && (
        <div>
          <div style={{ backgroundColor: 'var(--bg-card)', border: '2px solid var(--border-main)', padding: '12px 18px', borderRadius: '8px', marginBottom: '16px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
            <span style={{ fontSize: '16px', fontWeight: 'bold', color: 'var(--text-title)' }}>📌 SELECT ASSET & EXPIRY</span>
            <div style={{ display: 'flex', gap: '12px' }}>
                <select value={selectedCoin} onChange={(e) => setSelectedCoin(e.target.value)} style={{ padding: '10px', background: 'var(--bg-input)', color: 'white', border: '1px solid var(--border-main)', borderRadius: '6px', fontWeight: 'bold', fontSize: '15px' }}>
                    <option value="BTC">🪙 BTC</option><option value="ETH">🪙 ETH</option><option value="XAUT">🪙 XAUT</option>
                </select>
                {data?.options?.[selectedCoin]?.expiries?.length > 0 && (
                    <select value={selectedExpiry} onChange={(e) => handleExpiryChange(selectedCoin, e.target.value)} style={{ padding: '10px', background: 'var(--bg-input)', color: 'white', border: '1px solid var(--border-main)', borderRadius: '6px', fontWeight: 'bold', fontSize: '15px' }}>
                        {data.options[selectedCoin].expiries.map(exp => ( <option key={exp} value={exp}>📅 {exp}</option> ))}
                    </select>
                )}
            </div>
          </div>

          <div style={{ backgroundColor: 'var(--bg-card)', border: '2px solid var(--border-main)', padding: '16px 22px', borderRadius: '8px', marginBottom: '12px' }}>
            <span style={{ fontSize: '16px', fontWeight: 'bold', color: 'var(--text-title)' }}>📈 LIVE BSM OPTION CHAIN</span>
          </div>
          <div className="enhanced-option-chain">
            <OptionChainViewer htmlString={data?.options?.[selectedCoin]?.html_data?.[selectedExpiry]} coin={selectedCoin} liveSpotPrice={liveSpotPrice} />
          </div>

          <div style={{ marginTop: '20px' }}>
              <div style={{ border: '1px solid var(--border-main)', padding: '16px', borderRadius: '8px', backgroundColor: 'var(--bg-card)', marginBottom: '20px' }}>
                  <div style={{fontSize: '15px', display: 'flex', justifyContent: 'space-between', marginBottom: '12px', alignItems: 'center'}}>
                      <span style={{color: 'var(--text-title)'}}><span style={{color: '#f59e0b'}}>●</span> {selectedCoin}USD Live Spot Chart + Magical Lines</span>
                      <PriceTicker price={liveSpotPrice} />
                  </div>
                  <LiveChart symbol={`${selectedCoin}USD`} data={data} currentUser={currentUser} theme={theme} selectedExpiry={selectedExpiry} isOption={false} />
                  <div style={{ backgroundColor: 'var(--bg-main)', border: '1px dashed var(--border-main)', padding: '12px', borderRadius: '6px', marginTop: '12px' }}>
                    <div style={{color: '#ef4444', marginBottom: '6px', display: 'flex', alignItems: 'center', fontSize: '15px'}}>
                        STATUS: {selectedSpotSetup.status} 
                        {selectedSpotSetup.status.includes('LIVE') && (
                            <>
                                <span style={{color: 'var(--text-main)', margin: '0 10px'}}>|</span>
                                P&L: <span style={{color: selectedSpotSetup.live_pnl >= 0 ? '#10b981' : '#ef4444', marginLeft: '6px'}}>${Number(selectedSpotSetup.live_pnl || 0).toFixed(2)}</span>
                                <button onClick={handleKillSwitch} style={{background: 'transparent', border: '1px solid #ef4444', color: '#ef4444', borderRadius: '4px', padding: '2px 8px', fontSize: '12px', cursor: 'pointer', marginLeft: '12px'}}>🧹 CLEAR</button>
                            </>
                        )}
                    </div>
                    <div style={{display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 1fr', gap: '6px', color: 'var(--text-main)', fontSize: '14px'}}>
                      <div>ENTRY: {selectedSpotSetup.entry}</div><div>SL: {selectedSpotSetup.sl}</div><div>T1: {selectedSpotSetup.t1}</div><div>T2: {selectedSpotSetup.t2}</div>
                    </div>
                  </div>
              </div>

              <div style={{ display: 'flex', gap: '20px', flexWrap: 'wrap', marginBottom: '20px' }}>
                  <div style={{ flex: 1, border: '1px solid var(--border-main)', padding: '16px', borderRadius: '8px', backgroundColor: 'var(--bg-card)', minWidth: '350px' }}>
                    <div style={{color: '#10b981', fontSize: '15px', marginBottom: '12px', fontWeight: 'bold'}}><span><span style={{color: '#10b981'}}>●</span> CE CHART {ceChartSymbol ? ceChartSymbol.split('-').slice(0, 3).join('-') : ''}</span></div>
                    {ceChartSymbol ? <LiveChart symbol={ceChartSymbol} data={data} currentUser={currentUser} theme={theme} selectedExpiry={selectedExpiry} isOption={true} /> : <div style={{height: '320px', display:'flex', alignItems:'center', justifyContent:'center'}}>No Strike found</div>}
                  </div>
                  <div style={{ flex: 1, border: '1px solid var(--border-main)', padding: '16px', borderRadius: '8px', backgroundColor: 'var(--bg-card)', minWidth: '350px' }}>
                    <div style={{color: '#ef4444', fontSize: '15px', marginBottom: '12px', fontWeight: 'bold'}}><span><span style={{color: '#ef4444'}}>●</span> PE CHART {peChartSymbol ? peChartSymbol.split('-').slice(0, 3).join('-') : ''}</span></div>
                    {peChartSymbol ? <LiveChart symbol={peChartSymbol} data={data} currentUser={currentUser} theme={theme} selectedExpiry={selectedExpiry} isOption={true} /> : <div style={{height: '320px', display:'flex', alignItems:'center', justifyContent:'center'}}>No Strike found</div>}
                  </div>
              </div>
          </div>

          <div style={{ backgroundColor: 'var(--bg-card)', border: '2px solid var(--border-main)', padding: '20px', borderRadius: '8px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px dashed var(--border-main)', paddingBottom: '12px', marginBottom: '16px' }}>
              <h3 style={{ color: '#f59e0b', margin: 0 }}>📜 SHIFT HISTORY ({selectedCoin})</h3>
              <button onClick={() => setShowHistoryModal(true)} style={{ padding: '8px 16px', background: '#3b82f6', color: 'white', border: 'none', borderRadius: '6px', cursor: 'pointer', fontWeight: 'bold', fontSize: '14px' }}>📊 OPEN FULL MATRIX MODAL</button>
            </div>
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '14px', minWidth: '650px' }}>
                  <thead>
                    <tr style={{ color: '#38bdf8', borderBottom: '1px solid var(--border-main)' }}>
                        <th style={{ padding: '10px' }}>TIME</th><th style={{ padding: '10px' }}>SPOT PRICE</th><th style={{ padding: '10px' }}>SUPPORT / RESISTANCE</th><th style={{ padding: '10px' }}>SHIFTED</th><th style={{ padding: '10px' }}>DIRECTION</th>
                    </tr>
                  </thead>
                  <tbody>
                    {coinHistory.length > 0 ? coinHistory.map((h, i) => (
                        <tr key={i} style={{ borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
                            <td style={{ padding: '12px 10px', color: 'var(--text-white)' }}>{h.time}</td><td style={{ padding: '12px 10px', color: '#10b981', fontWeight: 'bold' }}>${h.spot_price}</td><td style={{ padding: '12px 10px', color: '#f59e0b' }}>{h.support_resistance_text}</td><td style={{ padding: '12px 10px', color: '#38bdf8' }}>{h.shifted}</td><td style={{ padding: '12px 10px', color: (h.direction || "").toLowerCase() === 'bullish' ? '#10b981' : '#ef4444', fontWeight: 'bold' }}>{h.direction}</td>
                        </tr>
                    )) : <tr><td colSpan="5" style={{ padding: '24px', textAlign: 'center', color: 'var(--text-main)' }}>⏳ Waiting for history logs to populate...</td></tr>}
                  </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

            {activeNav === "QUANT_PILOT" && (
        <div style={{ width: '100%', height: 'calc(100vh - 150px)', minHeight: '560px', display: 'flex', flexDirection: 'column', borderRadius: '12px', overflow: 'hidden', border: '1px solid #38bdf8', backgroundColor: '#050814' }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '8px 14px', backgroundColor: '#0b1120', borderBottom: '1px solid #1e293b', gap: '8px', flexWrap: 'wrap' }}>
            <span style={{ color: '#38bdf8', fontWeight: 'bold', fontSize: '14px' }}>🛸 QUANT PILOT — 7-Agent Liquidity Sweep Desk</span>
            <span style={{ color: '#94a3b8', fontSize: '12px' }}>Backend: {localStorage.getItem('qp_backend_url') || QP_API_BASE}</span>
          </div>
          <iframe
            title="Quant Pilot"
            src={`./quant-pilot/index.html?qp_api=${encodeURIComponent(localStorage.getItem('qp_backend_url') || QP_API_BASE)}`}
            style={{ width: '100%', flex: 1, border: 'none', backgroundColor: '#050814' }}
            allow="clipboard-read; clipboard-write"
          />
        </div>
      )}

      {activeNav === "BACKTEST" && <Backtest baseUrl={API_URL} />}
      {activeNav === "ANALYTICS" && <AnalyticsPanel currentUser={currentUser} analyticsData={analyticsData} API_URL={API_URL} getAuthHeaders={getAuthHeaders} fetchAnalytics={fetchAnalytics} fetchData={fetchData} />}
      
      {activeNav === "SETTINGS" && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
          
          <div style={{ backgroundColor: 'var(--bg-card)', border: '2px solid #3b82f6', padding: '30px', borderRadius: '10px', boxShadow: 'inset 0 0 20px rgba(59, 130, 246, 0.1)' }}>
            <h2 style={{ color: '#38bdf8', marginTop: 0, marginBottom: '10px', fontSize: '24px' }}>⏱️ MULTI-TIMEFRAME (MTF) ENGINE</h2>
            <p style={{ color: 'var(--text-main)', fontSize: '16px', marginBottom: '30px', lineHeight: '1.5' }}>
              Select the heartbeat of your Technical Strategies. This shifts the core analysis mechanism for all Breakout and Reversal models.
            </p>
            
            <div style={{ display: 'flex', gap: '25px', flexWrap: 'wrap' }}>
              <div 
                onClick={() => saveConfigWithImmediateEffect('1m')}
                style={{ flex: 1, minWidth: '300px', padding: '25px', border: configForm.timeframe_mode === '1m' ? '3px solid #10b981' : '2px solid var(--border-main)', borderRadius: '12px', cursor: 'pointer', backgroundColor: configForm.timeframe_mode === '1m' ? 'rgba(16, 185, 129, 0.1)' : 'var(--bg-input)' }}
              >
                 <h3 style={{ color: '#10b981', marginTop: 0, fontSize: '22px' }}>⚡ SCALPING MODE (1m / 5m / 15m)</h3>
                 <ul style={{ color: 'var(--text-white)', fontSize: '16px', paddingLeft: '20px' }}>
                    <li><b>Base Trigger:</b> 1 Minute Candle Close</li>
                    <li><b>Trend Confirmation:</b> 5 Min & 15 Min</li>
                    <li><b>Style:</b> Fast execution, quick momentum scalps.</li>
                 </ul>
              </div>

              <div 
                onClick={() => saveConfigWithImmediateEffect('3m')}
                style={{ flex: 1, minWidth: '300px', padding: '25px', border: configForm.timeframe_mode === '3m' ? '3px solid #f59e0b' : '2px solid var(--border-main)', borderRadius: '12px', cursor: 'pointer', backgroundColor: configForm.timeframe_mode === '3m' ? 'rgba(245, 158, 11, 0.1)' : 'var(--bg-input)' }}
              >
                 <h3 style={{ color: '#f59e0b', marginTop: 0, fontSize: '22px' }}>📈 INTRADAY MODE (3m / 15m / 1H)</h3>
                 <ul style={{ color: 'var(--text-white)', fontSize: '16px', paddingLeft: '20px' }}>
                    <li><b>Base Trigger:</b> 3 Minute Candle Close</li>
                    <li><b>Trend Confirmation:</b> 15 Min & 1 Hour</li>
                    <li><b>Style:</b> High accuracy, fewer false breakouts.</li>
                 </ul>
              </div>
            </div>
          </div>

          <SettingsPanel configForm={configForm} setConfigForm={setConfigForm} showKeys={showKeys} setShowKeys={setShowKeys} isKeySaved={isKeySaved} toggleBrowserNotifications={toggleBrowserNotifications} saveConfig={saveConfig} />
          
        </div>
      )}

      {/* 🔥 BOTTOM NAV BAR BINA TF MODE KE 🔥 */}
      <div className="bottom-nav">
         {isOwner && ( <button className={`nav-btn ${activeNav === "OWNER_PANEL" ? "active" : ""}`} onClick={() => setActiveNav("OWNER_PANEL")}><span>👑</span>OWNER</button> )}
         <button className={`nav-btn ${activeNav === "DASHBOARD" ? "active" : ""}`} onClick={() => setActiveNav("DASHBOARD")}><span>📊</span>DASHBOARD</button>
         <button className={`nav-btn ${activeNav === "POSITIONS" ? "active" : ""}`} onClick={() => setActiveNav("POSITIONS")}><span>💼</span>POSITIONS</button>
         <button className={`nav-btn ${activeNav === "CHAIN" ? "active" : ""}`} onClick={() => setActiveNav("CHAIN")}><span>⛓️</span>CHAIN/CHARTS</button>
         <button className={`nav-btn ${activeNav === "BACKTEST" ? "active" : ""}`} onClick={() => setActiveNav("BACKTEST")}><span>🧪</span>BACKTEST</button>
         <button className={`nav-btn ${activeNav === "QUANT_PILOT" ? "active" : ""}`} onClick={() => setActiveNav("QUANT_PILOT")}><span>🛸</span>QUANT PILOT</button>
         <button className={`nav-btn ${activeNav === "ANALYTICS" ? "active" : ""}`} onClick={() => setActiveNav("ANALYTICS")}><span>📈</span>ANALYTICS</button>
         <button className={`nav-btn ${activeNav === "SETTINGS" ? "active" : ""}`} onClick={() => setActiveNav("SETTINGS")}><span>⚙️</span>SETTINGS</button>
      </div>

      {/* FLOATING AI CHAT BUTTON */}
      <button 
        onClick={() => setShowChat(!showChat)}
        style={{
          position: 'fixed', bottom: '100px', right: '20px', zIndex: 9999,
          backgroundColor: '#38bdf8', color: '#000', border: 'none',
          borderRadius: '50%', width: '60px', height: '60px',
          fontSize: '28px', cursor: 'pointer', boxShadow: '0 0 15px rgba(56,189,248,0.5)',
          display: 'flex', justifyContent: 'center', alignItems: 'center'
        }}
      >
        {showChat ? '✖' : '💬'}
      </button>

      {/* FLOATING AI CHAT WINDOW */}
      {showChat && (
        <div style={{
          position: 'fixed', bottom: '170px', right: '20px', zIndex: 9998,
          width: '350px', height: '450px', backgroundColor: 'var(--bg-card)',
          border: '2px solid #38bdf8', borderRadius: '12px',
          display: 'flex', flexDirection: 'column', boxShadow: '0 0 20px rgba(0,0,0,0.8)'
        }}>
          <div style={{ padding: '15px', backgroundColor: 'rgba(56,189,248,0.1)', borderBottom: '1px solid var(--border-main)', display: 'flex', alignItems: 'center', gap: '10px', borderRadius: '10px 10px 0 0' }}>
            <span style={{ fontSize: '20px' }}>🤖</span>
            <span style={{ color: '#38bdf8', fontWeight: 'bold' }}>Yunay AI Copilot (Voice Enabled)</span>
          </div>
          
          <div style={{ flex: 1, padding: '15px', overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: '10px' }}>
            {chatMessages.map((msg, idx) => (
              <div key={idx} style={{ alignSelf: msg.role === 'user' ? 'flex-end' : 'flex-start', backgroundColor: msg.role === 'user' ? '#38bdf8' : 'var(--bg-input)', color: msg.role === 'user' ? '#000' : 'var(--text-white)', padding: '10px 14px', borderRadius: '12px', maxWidth: '85%', fontSize: '14px', fontWeight: 'bold', lineHeight: '1.4' }}>
                {msg.text}
              </div>
            ))}
            {isChatLoading && (
              <div style={{ alignSelf: 'flex-start', backgroundColor: 'var(--bg-input)', color: '#38bdf8', padding: '10px 14px', borderRadius: '12px', fontSize: '14px', fontStyle: 'italic', fontWeight: 'bold' }}>
                Yunay is thinking... ⏳
              </div>
            )}
            <div ref={chatEndRef} />
          </div>
          
          <div style={{ padding: '10px', borderTop: '1px solid var(--border-main)', display: 'flex', gap: '8px', alignItems: 'center' }}>
            <button 
              onClick={handleVoiceInput}
              style={{ padding: '10px 12px', backgroundColor: isListening ? '#ef4444' : 'var(--bg-input)', border: '1px solid var(--border-main)', borderRadius: '6px', cursor: 'pointer', fontSize: '16px' }}
              title="Bol kar type karein"
            >
              {isListening ? '🔴' : '🎙️'}
            </button>

            <input 
              type="text" 
              value={chatInput}
              onChange={(e) => setChatInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleSendMessage()}
              placeholder="Ask AI or speak..."
              style={{ flex: 1, padding: '10px', borderRadius: '6px', border: '1px solid var(--border-main)', backgroundColor: 'var(--bg-input)', color: 'white', fontWeight: 'bold' }}
            />

            <button onClick={handleSendMessage} style={{ padding: '10px 12px', backgroundColor: '#38bdf8', border: 'none', borderRadius: '6px', cursor: 'pointer', fontWeight: '900', color: 'black' }}>
              SEND
            </button>
          </div>
        </div>
      )}

      <div className="disclaimer-wrap"><div className="disclaimer-text">⚠️ DISCLAIMER: I AM NOT A SEBI REGISTERED INVESTMENT ADVISOR. THIS PLATFORM AND ITS ALGORITHMS ARE PURELY FOR EDUCATIONAL AND PAPER TRADING PURPOSES. TRADING IN FINANCIAL MARKETS INVOLVES HIGH RISK. PLEASE CONSULT A CERTIFIED FINANCIAL ADVISOR BEFORE INVESTING YOUR CAPITAL. ⚠️</div></div>

      <HistoryModal isOpen={showHistoryModal} onClose={() => setShowHistoryModal(false)} selectedCoin={selectedCoin} scenario={data?.options?.[selectedCoin]?.history?.[0]?.scenario || '1'} historyData={data?.options?.[selectedCoin]?.history || []} magicalLines={data?.options?.[selectedCoin]?.reversals_data?.[selectedExpiry || data?.options?.[selectedCoin]?.expiries?.[0]] || {}} />
      <UpgradeModal isOpen={showUpgradeModal} onClose={() => setShowUpgradeModal(false)} />

      {showAIModal && (
        <div style={{ position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: 'rgba(0,0,0,0.85)', display: 'flex', justifyContent: 'center', alignItems: 'center', zIndex: 10000, padding: '20px' }}>
            <div style={{ backgroundColor: 'var(--bg-card)', border: '2px solid #38bdf8', borderRadius: '8px', padding: '25px', width: '100%', maxWidth: '600px', boxShadow: '0 0 20px rgba(56, 189, 248, 0.4)', maxHeight: '90vh', overflowY: 'auto', position: 'relative' }}>
                <button onClick={() => setShowAIModal(false)} style={{ position: 'absolute', top: '15px', right: '15px', background: 'transparent', border: 'none', color: 'var(--text-main)', fontSize: '20px', cursor: 'pointer' }}>✖</button>
                <h2 style={{ color: '#38bdf8', marginTop: 0, display: 'flex', alignItems: 'center', gap: '10px' }}>🧠 AI ANALYSIS REPORT</h2>
                
                <div style={{ display: 'flex', gap: '15px', marginBottom: '20px' }}>
                    <div style={{ flex: 1, backgroundColor: 'var(--bg-input)', padding: '15px', borderRadius: '6px', border: '1px solid var(--border-main)', textAlign: 'center' }}>
                        <div style={{ color: 'var(--text-main)', fontSize: '12px', fontWeight: 'bold', marginBottom: '5px' }}>CURRENT OUTLOOK</div>
                        <div style={{ fontSize: '24px', fontWeight: '900', color: data?.ai_sentiment?.outlook === 'BULLISH' ? '#10b981' : (data?.ai_sentiment?.outlook === 'BEARISH' ? '#ef4444' : '#f59e0b') }}>{data?.ai_sentiment?.outlook}</div>
                    </div>
                    <div style={{ flex: 1, backgroundColor: 'var(--bg-input)', padding: '15px', borderRadius: '6px', border: '1px solid var(--border-main)', textAlign: 'center' }}>
                        <div style={{ color: 'var(--text-main)', fontSize: '12px', fontWeight: 'bold', marginBottom: '5px' }}>SENTIMENT SCORE</div>
                        <div style={{ fontSize: '24px', fontWeight: '900', color: data?.ai_sentiment?.score > 0 ? '#10b981' : (data?.ai_sentiment?.score < 0 ? '#ef4444' : '#f59e0b') }}>{data?.ai_sentiment?.score > 0 ? `+${data?.ai_sentiment?.score}` : data?.ai_sentiment?.score}</div>
                    </div>
                </div>

                <h4 style={{ color: 'var(--text-white)', marginBottom: '8px', borderBottom: '1px dashed var(--border-main)', paddingBottom: '5px' }}>🤖 WHY? (REASONING)</h4>
                <p style={{ color: '#cbd5e1', fontSize: '15px', lineHeight: '1.6', marginBottom: '20px', backgroundColor: 'rgba(255,255,255,0.05)', padding: '12px', borderRadius: '6px' }}>
                    {data?.ai_sentiment?.reasoning || "Analyzing live market conditions..."}
                </p>

                <h4 style={{ color: 'var(--text-white)', marginBottom: '8px', borderBottom: '1px dashed var(--border-main)', paddingBottom: '5px' }}>📰 TOP LIVE NEWS ANALYZED</h4>
                <ul style={{ color: 'var(--text-main)', fontSize: '13px', paddingLeft: '20px', lineHeight: '1.5' }}>
                    {data?.ai_sentiment?.news ? data.ai_sentiment.news.split('. ').filter(n => n.trim().length > 0).map((n, i) => (
                        <li key={i} style={{marginBottom: '6px'}}>{n}</li>
                    )) : <li>No latest news found.</li>}
                </ul>
            </div>
        </div>
      )}
    </div>
  );
};

export default function AppWrapper() {
  return (
    <ErrorBoundary>
      <style dangerouslySetInnerHTML={{ __html: `
          * { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", sans-serif !important; font-weight: 800 !important; box-sizing: border-box; }
          :root, .theme-dark { --bg-main: #06090e; --bg-card: #0d131f; --bg-input: #131b2e; --bg-button: #131b2e; --border-main: #1e293b; --text-main: #38bdf8; --text-title: #fbbf24; --text-white: #ffffff; --log-bg: #000000; }
          .theme-light { --bg-main: #f1f5f9; --bg-card: #ffffff; --bg-input: #e2e8f0; --bg-button: #cbd5e1; --border-main: #94a3b8; --text-main: #0f172a; --text-title: #d97706; --text-white: #0f172a; --log-bg: #ffffff; }
          input[type="checkbox"] { accent-color: #3b82f6; width: 22px !important; height: 22px !important; cursor: pointer; }
          .price-default { color: var(--text-main); text-shadow: none; }
          .price-up { color: #10b981 !important; text-shadow: 0 0 12px #10b981; }
          .price-down { color: #ef4444 !important; text-shadow: 0 0 12px #ef4444; }
          @keyframes title-blink-colors { 0%, 100% { color: #10b981; text-shadow: 0 0 15px #10b981; } 33% { color: #ef4444; text-shadow: 0 0 15px #ef4444; } 66% { color: #ffff00; text-shadow: 0 0 15px #ffff00; } }
          .blinking-title { animation: title-blink-colors 1.5s linear infinite; font-size: 26px !important; text-transform: uppercase; letter-spacing: 0.5px; margin: 0; }
          div[style*="font-size: 13px"], div[style*="font-size: 14px"], div[style*="font-size: 16px"] { font-size: 20px !important; font-weight: 900 !important; line-height: 1.4 !important; }
          div[style*="font-size: 11px"], div[style*="font-size: 12px"] { font-size: 16px !important; font-weight: 700 !important; }
          div[style*="gridTemplateColumns"] span { font-size: 12px !important; font-weight: 600 !important; letter-spacing: 0.2px !important; }
          button { font-size: 12px !important; font-weight: 700 !important; letter-spacing: 0.2px !important; }
          .log-box-red, .log-box-green, .log-box-yellow, .log-box-blue, .log-box-white, .log-box-default { padding: 6px 10px !important; border-radius: 6px !important; border: 1px solid transparent; background-color: transparent; font-size: 12px !important; line-height: 1.4 !important; }
          .log-box-red span, .log-box-green span, .log-box-yellow span, .log-box-blue span, .log-box-white span, .log-box-default span { font-size: 12px !important; font-weight: 600 !important; }
          @keyframes pulse { 0% { transform: scale(1); box-shadow: 0 0 0 0 rgba(59, 130, 246, 0.7); } 70% { transform: scale(1.05); box-shadow: 0 0 0 10px rgba(59, 130, 246, 0); } 100% { transform: scale(1); box-shadow: 0 0 0 0 rgba(59, 130, 246, 0); } }
          @keyframes box-glow-green { 0%, 100% { background-color: rgba(16, 185, 129, 0.25); border-color: #10b981; color: #10b981; } 50% { background-color: #10b981; border-color: #10b981; color: #000000; } }
          @keyframes box-glow-yellow { 0%, 100% { background-color: rgba(245, 158, 11, 0.25); border-color: #f59e0b; color: #f59e0b; } 50% { background-color: #f59e0b; border-color: #f59e0b; color: #000000; } }
          @keyframes box-glow-blue { 0%, 100% { background-color: rgba(59, 130, 246, 0.25); border-color: #3b82f6; color: #38bdf8; } 50% { background-color: #3b82f6; border-color: #38bdf8; color: #ffffff; } }
          @keyframes box-linejoin-red { 0%, 100% { background-color: rgba(239, 68, 68, 0.25); border-color: #ef4444; color: #ef4444; } 50% { background-color: #ef4444; border-color: #ef4444; color: #ffffff; } }
          .log-box-green.blink { animation: box-glow-green 1.2s infinite; font-weight: bold; }
          .log-box-yellow.blink { animation: box-glow-yellow 1.2s infinite; font-weight: bold; }
          .log-box-blue.blink { animation: box-glow-blue 1.2s infinite; font-weight: bold; }
          .log-box-red.blink { animation: box-glow-red 1.2s infinite; font-weight: bold; }
          .log-box-red:not(.blink) { color: #ff4d4d !important; } .log-box-green:not(.blink) { color: #10b981 !important; } .log-box-blue:not(.blink) { color: #60a5fa !important; } .log-box-yellow:not(.blink) { color: #fbbf24 !important; } .log-box-white:not(.blink) { color: #ffffff !important; }
          .log-box-default { padding: 8px 12px; color: var(--text-main) !important; border: 1px solid transparent; background-color: transparent; }
          @keyframes scroll-left { 0% { transform: translateX(100%); } 100% { transform: translateX(-100%); } }
          .disclaimer-wrap { position: fixed; bottom: 0; left: 0; width: 100%; background-color: #ef4444; padding: 5px 0; z-index: 9998; overflow: hidden; box-shadow: 0 -2px 10px rgba(0,0,0,0.5); }
          .disclaimer-text { display: inline-block; white-space: nowrap; animation: scroll-left 25s linear infinite; color: white; font-size: 11px !important; font-weight: 700 !important; }
          .bottom-nav { position: fixed; bottom: 26px; left: 0; width: 100%; background-color: var(--bg-card); border-top: 2px solid var(--border-main); display: flex; flex-wrap: nowrap; justify-content: flex-start; align-items: center; overflow-x: auto; -webkit-overflow-scrolling: touch; scrollbar-width: none; padding: 6px 6px; gap: 4px; z-index: 9999; box-shadow: 0 -5px 15px rgba(0,0,0,0.3); }
          .bottom-nav::-webkit-scrollbar { display: none; }
          .nav-btn { background: transparent; border: none; color: #cbd5e1; display: flex; flex-direction: column; align-items: center; gap: 3px; font-size: 10px !important; cursor: pointer; font-weight: 700 !important; transition: all 0.2s ease; flex: 0 0 auto; min-width: 72px; padding: 3px 6px; white-space: nowrap; text-shadow: 0px 1px 2px rgba(0,0,0,0.8); }
          .nav-btn.active { color: #10b981; transform: translateY(-2px); }
          .nav-btn span { font-size: 16px !important; filter: grayscale(100%); opacity: 0.6; transition: all 0.2s ease; }
          .nav-btn.active span { filter: grayscale(0%); opacity: 1; transform: scale(1.1); }
          .nav-btn:hover { color: var(--text-main); }
          body, #root, .matrix-container, p, span, div, td, th, h1, h2, h3, h4, pre, code { user-select: text !important; -webkit-user-select: text !important; }
          html, body, #root { -webkit-overflow-scrolling: touch; overflow-x: auto; font-size: 12px !important; }
          .matrix-container h1 { font-size: 16px !important; }
          .matrix-container h2 { font-size: 14px !important; }
          .matrix-container h3 { font-size: 13px !important; }
          .matrix-container h4 { font-size: 12px !important; }
          .matrix-container p, .matrix-container label, .matrix-container input, .matrix-container select, .matrix-container td, .matrix-container th { font-size: 12px !important; }
          .enhanced-option-chain { height: 55vh !important; min-height: 350px; overflow: auto !important; background-color: var(--bg-card); border: 2px solid var(--border-main); border-radius: 8px; margin-bottom: 20px; position: relative; }
          .enhanced-option-chain table { border-collapse: separate !important; border-spacing: 0 !important; width: 100%; margin: 0 !important; }
          .enhanced-option-chain > div { height: 100% !important; overflow: visible !important; }
      `}} />
      <MatrixApp />
      <ToastContainer position="bottom-right" autoClose={3000} theme="dark" />
    </ErrorBoundary>
  );
}
