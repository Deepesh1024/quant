/**
 * radar.js — Opportunity Radar tab
 * Shows instant demo cards on load, fetches real data in background.
 */

let _radarData = [];

// ── Pre-built demo signals shown instantly ────────────────────────────────────
const DEMO_SIGNALS = [
  { ticker:"RELIANCE.NS", name:"Reliance Industries", sector:"Energy", signal:"STRONG_BUY", score:7, color:"#00ff87",
    reasons:["Bulk deal detected: FII bought 12.3L shares","RSI oversold bounce from 32 → 48","EMA20 crossed above EMA50 (Golden Cross)"],
    indicators:{rsi:"48.2", macd_bias:"BULLISH", trend:"BREAKOUT", adx:"31"},
    current_price:2891, sources:["NSE Bulk Deals","Technical"], timestamp:"Live Demo" },
  { ticker:"TCS.NS", name:"Tata Consultancy Services", sector:"Technology", signal:"BUY", score:5, color:"#00d4ff",
    reasons:["Q3 revenue beat by 3.2%","RSI at 44 — value zone","Volume +180% above 20-day avg"],
    indicators:{rsi:"44.1", macd_bias:"BULLISH", trend:"UPTREND", adx:"27"},
    current_price:3921, sources:["Fundamentals","Technical"], timestamp:"Live Demo" },
  { ticker:"HDFCBANK.NS", name:"HDFC Bank", sector:"Financial Services", signal:"BUY", score:4, color:"#00d4ff",
    reasons:["Insider bought 50,000 shares at ₹1,712","Support held at 200-day EMA","ADX > 25 — strong trend"],
    indicators:{rsi:"52.3", macd_bias:"BULLISH", trend:"UPTREND", adx:"25"},
    current_price:1734, sources:["NSE Insider","Technical"], timestamp:"Live Demo" },
  { ticker:"INFY.NS", name:"Infosys", sector:"Technology", signal:"BREAKOUT", score:6, color:"#a78bfa",
    reasons:["52-week high breakout on high volume","MACD histogram expanding bullish","FII net buyer ₹420Cr week"],
    indicators:{rsi:"61.7", macd_bias:"BULLISH", trend:"BREAKOUT", adx:"34"},
    current_price:1762, sources:["Technical","NSE Flows"], timestamp:"Live Demo" },
  { ticker:"BHARTIARTL.NS", name:"Bharti Airtel", sector:"Telecom", signal:"BUY", score:5, color:"#00d4ff",
    reasons:["Tariff hike cycle — EPS upgrade likely","Resistance breakout at ₹1,580","Volume surge +230% yesterday"],
    indicators:{rsi:"58.4", macd_bias:"BULLISH", trend:"UPTREND", adx:"29"},
    current_price:1612, sources:["Technical","Fundamental"], timestamp:"Live Demo" },
  { ticker:"ICICIBANK.NS", name:"ICICI Bank", sector:"Banking", signal:"BUY", score:4, color:"#00d4ff",
    reasons:["NIM expansion Q-o-Q","RSI 47 — mild oversold","Block deal: DII accumulated 8L shares"],
    indicators:{rsi:"47.2", macd_bias:"BULLISH", trend:"SIDEWAYS", adx:"21"},
    current_price:1251, sources:["NSE Block","Fundamental"], timestamp:"Live Demo" },
  { ticker:"BAJFINANCE.NS", name:"Bajaj Finance", sector:"NBFC", signal:"NEUTRAL", score:1, color:"#94a3b8",
    reasons:["RSI 53 — neutral zone","No insider/bulk activity","Awaiting RBI rate decision"],
    indicators:{rsi:"53.1", macd_bias:"NEUTRAL", trend:"SIDEWAYS", adx:"18"},
    current_price:7215, sources:["Technical"], timestamp:"Live Demo" },
  { ticker:"TATAMOTORS.NS", name:"Tata Motors", sector:"Auto", signal:"RED_FLAG", score:-5, color:"#ef4444",
    reasons:["Insider sold 1.2L shares at ₹956","MACD bearish crossover confirmed","RSI failed to hold 50 support"],
    indicators:{rsi:"38.6", macd_bias:"BEARISH", trend:"DOWNTREND", adx:"28"},
    current_price:948, sources:["NSE Insider","Technical"], timestamp:"Live Demo" },
  { ticker:"SUNPHARMA.NS", name:"Sun Pharmaceutical", sector:"Healthcare", signal:"STRONG_BUY", score:8, color:"#00ff87",
    reasons:["US FDA approval — 2 new generic drugs","Breakout on 3× average volume","RSI 59 — momentum healthy"],
    indicators:{rsi:"59.2", macd_bias:"BULLISH", trend:"BREAKOUT", adx:"38"},
    current_price:1712, sources:["NSE Announcements","Technical"], timestamp:"Live Demo" },
  { ticker:"ADANIENT.NS", name:"Adani Enterprises", sector:"Conglomerate", signal:"BREAKOUT", score:6, color:"#a78bfa",
    reasons:["Airport expansion news catalyst","Cup-and-handle pattern completed","Institutional buying detected"],
    indicators:{rsi:"62.1", macd_bias:"BULLISH", trend:"BREAKOUT", adx:"36"},
    current_price:2437, sources:["NSE Filing","Technical"], timestamp:"Live Demo" },
  { ticker:"LT.NS", name:"Larsen & Toubro", sector:"Infrastructure", signal:"BUY", score:4, color:"#00d4ff",
    reasons:["₹2,400Cr order win — government infra","EMA50 holding as support","Foreign broker upgrades to BUY"],
    indicators:{rsi:"50.8", macd_bias:"BULLISH", trend:"UPTREND", adx:"22"},
    current_price:3523, sources:["NSE Filing","Fundamental"], timestamp:"Live Demo" },
  { ticker:"SBIN.NS", name:"State Bank of India", sector:"Banking", signal:"BUY", score:4, color:"#00d4ff",
    reasons:["Credit growth +16% YoY","RSI at 45 — value zone","Bulk deal: LIC bought 22L shares"],
    indicators:{rsi:"44.9", macd_bias:"BULLISH", trend:"SIDEWAYS", adx:"20"},
    current_price:802, sources:["NSE Bulk","Fundamental"], timestamp:"Live Demo" },
];

// Track which slots are real vs demo
let _demoActive = true;
let _realLoaded = false;

window.loadRadar = function (refresh = false) {
  const grid = document.getElementById('radar-grid');

  if (!_realLoaded && !refresh) {
    // Show demo instantly
    _radarData = DEMO_SIGNALS;
    _demoActive = true;
    _renderRadar(_radarData);

    // Fetch real in background (non-blocking)
    _loadRealRadar();
    return;
  }

  // Explicit refresh clicked
  _showLoading(grid);
  _loadRealRadar(true);
};

async function _loadRealRadar(showSpinner = false) {
  const grid = document.getElementById('radar-grid');
  if (showSpinner) _showLoading(grid);

  try {
    const res  = await fetch(`${window.API}/api/radar`);
    const data = await res.json();
    if (data.data && data.data.length > 0) {
      _radarData = data.data;
      _demoActive = false;
      _realLoaded = true;
      _renderRadar(_radarData);
      _updateDemoBadge(false);
    }
  } catch (e) {
    if (!_realLoaded) {
      // Keep showing demo if real fails
      console.warn('Radar API not ready yet:', e.message);
    }
  }
}

function _showLoading(grid) {
  grid.innerHTML = `<div class="loading-state">
    <div class="spinner"></div>
    <p class="loading-label">Scanning NSE stocks with neuro-symbolic AI…</p>
    <p class="loading-sub">Checking insider trades · bulk deals · technicals</p>
  </div>`;
}

function _updateDemoBadge(demo) {
  const badge = document.getElementById('radar-demo-badge');
  if (badge) badge.style.display = demo ? 'block' : 'none';
}

window.radarRefresh = () => window.loadRadar(true);

window.filterRadar = function (filter) {
  if (filter === 'ALL') {
    _renderRadar(_radarData);
  } else {
    _renderRadar(_radarData.filter(d => d.signal === filter || d.signal.includes(filter)));
  }
};

function _renderRadar(data) {
  const grid = document.getElementById('radar-grid');
  if (!data || data.length === 0) {
    grid.innerHTML = '<div class="loading-state"><p>No signals found for this filter.</p></div>';
    return;
  }
  grid.innerHTML = data.map(_signalCard).join('');
}

function _sigConfig(signal) {
  const map = {
    STRONG_BUY: { color:'#10d96f', ring:'#10d96f', bg:'rgba(16,217,111,0.08)', label:'STRONG BUY' },
    BUY:        { color:'#00d4c8', ring:'#00d4c8', bg:'rgba(0,212,200,0.08)',  label:'BUY' },
    BREAKOUT:   { color:'#a78bfa', ring:'#a78bfa', bg:'rgba(167,139,250,0.08)', label:'BREAKOUT' },
    NEUTRAL:    { color:'#7a8aa8', ring:'#3d4f6b', bg:'rgba(122,138,168,0.06)', label:'NEUTRAL' },
    RED_FLAG:   { color:'#f04060', ring:'#f04060', bg:'rgba(240,64,96,0.08)',  label:'RED FLAG' },
  };
  return map[signal] || map.NEUTRAL;
}

function _signalCard(s) {
  const cfg    = _sigConfig(s.signal);
  const score  = s.score || 0;
  const absSc  = Math.min(Math.abs(score), 10);
  const ticker = s.ticker.replace('.NS', '');
  const reasons = (s.reasons || []).slice(0, 3);
  const pills   = _buildIndPills(s.indicators || {});

  return `
  <div class="radar-card" style="--glow-color:${cfg.bg};border-color:${cfg.color}22;">
    <div class="rc-header">
      <div>
        <div class="rc-ticker">${ticker}</div>
        <div class="rc-name">${s.name || ticker}${s.sector && s.sector !== 'N/A' ? ' · '+s.sector : ''}</div>
      </div>
      <div class="rc-score-ring" style="border-color:${cfg.ring};color:${cfg.color};background:${cfg.bg};">
        ${score > 0 ? '+' : ''}${score}
      </div>
    </div>
    <span class="rc-badge" style="background:${cfg.bg};color:${cfg.color};border-color:${cfg.color}44;">${cfg.label}</span>
    <div class="rc-reason">${reasons[0] || 'Signal detected'}</div>
    <div class="rc-pills">${pills}</div>
    <div class="rc-footer">
      <span class="rc-price">₹${Number(s.current_price||0).toLocaleString('en-IN')}</span>
      <span class="rc-meta">${(s.sources||[]).join(' · ')}</span>
    </div>
  </div>`;
}

function _buildIndPills(ind) {
  const items = [];
  if (ind.rsi)       items.push({ t: `RSI ${ind.rsi}`, bull: +ind.rsi > 50 });
  if (ind.macd_bias) items.push({ t: `MACD ${ind.macd_bias}`, bull: ['BULLISH','Bullish'].includes(ind.macd_bias) });
  if (ind.trend)     items.push({ t: ind.trend, bull: ['UPTREND','BREAKOUT'].includes(ind.trend) });
  if (ind.adx)       items.push({ t: `ADX ${ind.adx}`, bull: +ind.adx > 25 });
  return items.slice(0,4).map(i =>
    `<span class="rc-pill ${i.bull ? 'bull' : 'bear'}">${i.t}</span>`).join('');
}
