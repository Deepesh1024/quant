/**
 * app.js — Main application orchestrator
 * Tab routing, stock list, global helpers.
 */

const API = 'http://localhost:8000';
window.API = API;

// ── Tab routing ──────────────────────────────────────────────────────────────
function switchTab(tabName) {
  document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
  document.getElementById(`tab-${tabName}`).classList.add('active');
  document.getElementById(`nav-${tabName}`).classList.add('active');

  if (tabName === 'radar' && !window._radarLoaded) {
    window._radarLoaded = true;
    window.loadRadar();
  }
  if (tabName === 'chart') {
    setTimeout(() => {
      if (window.Plotly) {
        document.querySelectorAll('.js-plotly-plot').forEach(el => Plotly.Plots.resize(el));
      }
    }, 80);
  }
}

document.querySelectorAll('.nav-item').forEach(btn => {
  btn.addEventListener('click', () => switchTab(btn.dataset.tab));
});

// ── Stock list ───────────────────────────────────────────────────────────────
const FALLBACK_STOCKS = [
  {ticker:"RELIANCE.NS",name:"RELIANCE"},{ticker:"TCS.NS",name:"TCS"},
  {ticker:"HDFCBANK.NS",name:"HDFCBANK"},{ticker:"INFY.NS",name:"INFY"},
  {ticker:"ICICIBANK.NS",name:"ICICIBANK"},{ticker:"KOTAKBANK.NS",name:"KOTAKBANK"},
  {ticker:"BAJFINANCE.NS",name:"BAJFINANCE"},{ticker:"SBIN.NS",name:"SBIN"},
  {ticker:"BHARTIARTL.NS",name:"BHARTIARTL"},{ticker:"ASIANPAINT.NS",name:"ASIANPAINT"},
  {ticker:"AXISBANK.NS",name:"AXISBANK"},{ticker:"LT.NS",name:"LT"},
  {ticker:"MARUTI.NS",name:"MARUTI"},{ticker:"SUNPHARMA.NS",name:"SUNPHARMA"},
  {ticker:"TITAN.NS",name:"TITAN"},{ticker:"WIPRO.NS",name:"WIPRO"},
  {ticker:"TATAMOTORS.NS",name:"TATAMOTORS"},{ticker:"TATASTEEL.NS",name:"TATASTEEL"},
  {ticker:"HCLTECH.NS",name:"HCLTECH"},{ticker:"ITC.NS",name:"ITC"},
  {ticker:"ADANIENT.NS",name:"ADANIENT"},{ticker:"DRREDDY.NS",name:"DRREDDY"},
  {ticker:"CIPLA.NS",name:"CIPLA"},{ticker:"DIVISLAB.NS",name:"DIVISLAB"},
];

function populateDropdown(stocks) {
  const sel = document.getElementById('ticker-select');
  sel.innerHTML = '<option value="">— Select Stock —</option>' +
    stocks.map(s => `<option value="${s.ticker}">${s.name}</option>`).join('');
}

async function loadStockList() {
  populateDropdown(FALLBACK_STOCKS);
  try {
    const res  = await fetch(`${API}/api/stocks`);
    const data = await res.json();
    if (data.stocks && data.stocks.length > 0) populateDropdown(data.stocks);
  } catch (e) {
    console.warn('Using fallback stock list:', e.message);
  }
}

// ── Filter bar (Radar) ───────────────────────────────────────────────────────
document.getElementById('radar-filters').addEventListener('click', e => {
  const btn = e.target.closest('.filter-btn');
  if (!btn) return;
  document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  window.filterRadar(btn.dataset.filter);
});

// ── Toggle pills (Chart indicators) ─────────────────────────────────────────
document.querySelectorAll('.toggle-pill').forEach(pill => {
  pill.addEventListener('click', () => {
    const cb = pill.querySelector('input[type=checkbox]');
    cb.checked = !cb.checked;
    pill.classList.toggle('on', cb.checked);
    // Re-render chart overlays if chart loaded
    if (window._currentChartData) window._applyOverlays && window._applyOverlays();
  });
});

// ── Format helpers ───────────────────────────────────────────────────────────
window.fmt = {
  pct:   v => v == null ? '—' : `${v > 0 ? '+' : ''}${parseFloat(v).toFixed(2)}%`,
  price: v => v == null ? '—' : `₹${parseFloat(v).toLocaleString('en-IN', {minimumFractionDigits:2, maximumFractionDigits:2})}`,
  num:   v => v == null ? '—' : parseFloat(v).toFixed(2),
};

// ── Init ─────────────────────────────────────────────────────────────────────
function init() {
  loadStockList();
  switchTab('radar');
  // Kick off background video pre-generation (non-blocking, daemon thread on server)
  if (window.preloadVideo) window.preloadVideo();
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', init);
} else {
  init();
}
