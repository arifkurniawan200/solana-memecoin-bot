#!/usr/bin/env python3
"""
Solana Memecoin Bot Dashboard
Run: python3 dashboard.py
Access: http://localhost:8899
"""
import json, os, sys, time, threading
from http.server import HTTPServer, SimpleHTTPRequestHandler
from datetime import datetime
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

DATA_DIR = "/home/ubuntu/solana-memecoin-bot/data"
CONFIG_DIR = "/home/ubuntu/solana-memecoin-bot/config"
SCAN_FILE = os.path.join(DATA_DIR, "scan_history.json")
TRADES_FILE = os.path.join(DATA_DIR, "trades.json")
BALANCE_FILE = os.path.join(DATA_DIR, "balance.json")
WALLETS_FILE = os.path.join(CONFIG_DIR, "wallets.json")

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Solana Memecoin Bot</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
:root{--bg:#0a0a0f;--card:#12121a;--border:#1e1e2e;--text:#e0e0e0;--dim:#666;--green:#00ff88;--red:#ff4444;--yellow:#ffaa00;--blue:#4488ff;--purple:#aa66ff}
body{background:var(--bg);color:var(--text);font-family:'JetBrains Mono',monospace;min-height:100vh;padding:20px}
.header{display:flex;justify-content:space-between;align-items:center;padding:20px 0;border-bottom:1px solid var(--border);margin-bottom:20px}
.header h1{font-size:24px;background:linear-gradient(135deg,var(--green),var(--blue));-webkit-background-clip:text;-webkit-text-fill-color:transparent}
.header .status{display:flex;align-items:center;gap:8px;font-size:13px;color:var(--dim)}
.dot{width:8px;height:8px;border-radius:50%;background:var(--green);animation:pulse 2s infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.3}}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin-bottom:20px}
.stat{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:16px}
.stat .label{font-size:11px;color:var(--dim);text-transform:uppercase;letter-spacing:1px;margin-bottom:4px}
.stat .value{font-size:24px;font-weight:700}
.stat .sub{font-size:12px;color:var(--dim);margin-top:2px}
.positive{color:var(--green)}.negative{color:var(--red)}.neutral{color:var(--yellow)}
.section{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:20px;margin-bottom:20px}
.section h2{font-size:16px;margin-bottom:16px;display:flex;align-items:center;gap:8px}
.section h2 .icon{font-size:20px}
table{width:100%;border-collapse:collapse;font-size:13px}
th{text-align:left;padding:10px 8px;border-bottom:1px solid var(--border);color:var(--dim);font-size:11px;text-transform:uppercase;letter-spacing:1px}
td{padding:10px 8px;border-bottom:1px solid #151520}
tr:hover{background:#151520}
.token-name{font-weight:600;color:#fff}
.risk-bar{display:inline-flex;gap:2px}
.risk-dot{width:10px;height:10px;border-radius:2px}
.risk-low{background:var(--green)}.risk-med{background:var(--yellow)}.risk-high{background:var(--red)}.risk-empty{background:#222}
.badge{display:inline-block;padding:2px 8px;border-radius:6px;font-size:11px;font-weight:600}
.badge-good{background:#00ff8820;color:var(--green);border:1px solid #00ff8840}
.badge-caution{background:#ffaa0020;color:var(--yellow);border:1px solid #ffaa0040}
.badge-skip{background:#ff444420;color:var(--red);border:1px solid #ff444440}
.badge-moderate{background:#4488ff20;color:var(--blue);border:1px solid #4488ff40}
.wallet-count{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:12px 16px;display:flex;align-items:center;gap:12px;margin-bottom:20px;font-size:13px}
.wallet-count .count{font-size:20px;font-weight:700;color:var(--blue)}
.refresh-btn{background:#1e1e2e;color:var(--text);border:1px solid var(--border);padding:8px 16px;border-radius:8px;cursor:pointer;font-size:12px;font-family:inherit}
.refresh-btn:hover{background:#2a2a3a}
.conviction{display:flex;align-items:center;gap:6px}
.conviction-bar{width:60px;height:6px;background:#222;border-radius:3px;overflow:hidden}
.conviction-fill{height:100%;border-radius:3px}
.empty{text-align:center;padding:40px;color:var(--dim)}
.sol-icon{color:var(--purple);font-weight:700}
.mint-addr{font-size:11px;color:var(--dim);font-family:monospace}
.footer{text-align:center;padding:20px;color:var(--dim);font-size:11px}
</style>
</head>
<body>
<div class="header">
  <h1>🤖 Solana Memecoin Bot</h1>
  <div class="status"><div class="dot"></div> <span id="status">Live</span> · <span id="clock"></span></div>
</div>

<div class="stats">
  <div class="stat">
    <div class="label">Balance</div>
    <div class="value sol-icon" id="balance">-- SOL</div>
    <div class="sub" id="balance_usd">$--</div>
  </div>
  <div class="stat">
    <div class="label">Open Positions</div>
    <div class="value" id="open_pos">--</div>
    <div class="sub" id="invested">Invested: -- SOL</div>
  </div>
  <div class="stat">
    <div class="label">Total P&L</div>
    <div class="value" id="total_pnl">-- SOL</div>
    <div class="sub" id="win_rate">Win rate: --%</div>
  </div>
  <div class="stat">
    <div class="label">Trades</div>
    <div class="value" id="total_trades">--</div>
    <div class="sub" id="w_l">W: -- / L: --</div>
  </div>
</div>

<div class="wallet-count">
  📡 Tracking <span class="count" id="wallet_count">--</span> wallets · Last scan: <span id="last_scan">--</span>
</div>

<div class="section">
  <h2><span class="icon">📊</span> Open Positions</h2>
  <table>
    <thead><tr><th>Token</th><th>Entry</th><th>Current</th><th>P&L</th><th>Conviction</th><th>Size</th><th>TP Count</th><th>Age</th></tr></thead>
    <tbody id="open_table"><tr><td colspan="8" class="empty">No open positions</td></tr></tbody>
  </table>
</div>

<div class="section">
  <h2><span class="icon">🔍</span> Recent Token Scans</h2>
  <table>
    <thead><tr><th>Token</th><th>Price</th><th>MC</th><th>Liq</th><th>Risk</th><th>Verdict</th><th>Buyers</th><th>Scanned</th></tr></thead>
    <tbody id="scan_table"><tr><td colspan="8" class="empty">No scans yet</td></tr></tbody>
  </table>
</div>

<div class="section">
  <h2><span class="icon">📜</span> Trade History</h2>
  <table>
    <thead><tr><th>Token</th><th>P&L %</th><th>P&L SOL</th><th>Reason</th><th>Time</th></tr></thead>
    <tbody id="history_table"><tr><td colspan="5" class="empty">No trades yet</td></tr></tbody>
  </table>
</div>

<div class="footer">Solana Memecoin Bot v1.0 · Helius RPC · DexScreener · <span id="footer_time"></span></div>

<script>
function updateClock(){
  const now = new Date();
  document.getElementById('clock').textContent = now.toLocaleTimeString();
  document.getElementById('footer_time').textContent = now.toLocaleString();
}
setInterval(updateClock, 1000);
updateClock();

function riskDots(score){
  let html = '<div class="risk-bar">';
  for(let i=0;i<5;i++){
    let cls = i < Math.ceil(score/20) ? (score >= 60 ? 'risk-high' : score >= 30 ? 'risk-med' : 'risk-low') : 'risk-empty';
    html += '<div class="risk-dot '+cls+'"></div>';
  }
  return html+'</div>';
}

function convictionBar(val){
  let color = val >= 67 ? 'var(--green)' : val >= 34 ? 'var(--yellow)' : 'var(--red)';
  return '<div class="conviction"><div class="conviction-bar"><div class="conviction-fill" style="width:'+val+'%;background:'+color+'"></div></div>'+val+'</div>';
}

function badge(verdict){
  if(!verdict) return '';
  let v = verdict.toLowerCase();
  let cls = v.includes('good') ? 'badge-good' : v.includes('moderate') ? 'badge-moderate' : v.includes('caution') ? 'badge-caution' : 'badge-skip';
  return '<span class="badge '+cls+'">'+verdict+'</span>';
}

function timeSince(ts){
  if(!ts) return '--';
  let d = typeof ts === 'string' ? new Date(ts) : new Date(ts * 1000);
  let s = Math.floor((Date.now() - d.getTime()) / 1000);
  if(s < 60) return s+'s ago';
  if(s < 3600) return Math.floor(s/60)+'m ago';
  if(s < 86400) return Math.floor(s/3600)+'h ago';
  return Math.floor(s/86400)+'d ago';
}

function fmt(n, d=4){ return n != null ? Number(n).toFixed(d) : '--'; }
function fmtUsd(n){ return n != null ? '$'+Number(n).toLocaleString(undefined,{maximumFractionDigits:0}) : '$--'; }
function fmtPrice(n){
  if(!n) return '--';
  n = Number(n);
  if(n < 0.000001) return '$'+n.toExponential(2);
  if(n < 0.01) return '$'+n.toFixed(8);
  return '$'+n.toFixed(6);
}

async function loadData(){
  try{
    const [summary, scans, wallets] = await Promise.all([
      fetch('/api/summary').then(r=>r.json()),
      fetch('/api/scans').then(r=>r.json()),
      fetch('/api/wallets').then(r=>r.json()),
    ]);

    // Stats
    document.getElementById('balance').textContent = fmt(summary.balance_sol) + ' SOL';
    document.getElementById('balance_usd').textContent = '$' + fmt(summary.balance_usd, 2);
    document.getElementById('open_pos').textContent = summary.open_positions;
    document.getElementById('invested').textContent = 'Invested: ' + fmt(summary.total_invested_sol) + ' SOL';
    let pnlEl = document.getElementById('total_pnl');
    pnlEl.textContent = (summary.total_pnl_sol >= 0 ? '+' : '') + fmt(summary.total_pnl_sol) + ' SOL';
    pnlEl.className = 'value ' + (summary.total_pnl_sol >= 0 ? 'positive' : 'negative');
    document.getElementById('win_rate').textContent = 'Win rate: ' + summary.win_rate + '%';
    document.getElementById('total_trades').textContent = summary.total_trades;
    document.getElementById('w_l').innerHTML = '<span class="positive">W: '+summary.wins+'</span> / <span class="negative">L: '+summary.losses+'</span>';

    // Wallet count
    document.getElementById('wallet_count').textContent = wallets.count || 0;
    document.getElementById('last_scan').textContent = summary.last_scan || '--';

    // Open positions
    let ot = document.getElementById('open_table');
    if(summary.open_positions_data && summary.open_positions_data.length > 0){
      ot.innerHTML = summary.open_positions_data.map(p => {
        let pnl = p.current_price && p.entry_price ? ((p.current_price - p.entry_price) / p.entry_price * 100) : 0;
        let pnlCls = pnl >= 0 ? 'positive' : 'negative';
        return '<tr><td><span class="token-name">'+(p.symbol||'???')+'</span><br><span class="mint-addr">'+p.mint+'</span></td>'
          +'<td>'+fmtPrice(p.entry_price)+'</td>'
          +'<td>'+fmtPrice(p.current_price)+'</td>'
          +'<td class="'+pnlCls+'">'+(pnl>=0?'+':'')+pnl.toFixed(1)+'%</td>'
          +'<td>'+convictionBar(p.conviction||0)+'</td>'
          +'<td>'+fmt(p.sol_amount)+' SOL</td>'
          +'<td>'+(p.tp_count||0)+'</td>'
          +'<td>'+timeSince(p.opened_at)+'</td></tr>';
      }).join('');
    } else {
      ot.innerHTML = '<tr><td colspan="8" class="empty">No open positions — waiting for signals</td></tr>';
    }

    // Scans
    let st = document.getElementById('scan_table');
    if(scans && scans.length > 0){
      st.innerHTML = scans.slice(0,20).map(s => {
        let riskCls = s.risk_score >= 60 ? 'badge-skip' : s.risk_score >= 30 ? 'badge-caution' : 'badge-good';
        return '<tr><td><span class="token-name">'+(s.symbol||'???')+'</span><br><span class="mint-addr">'+(s.mint||'').substring(0,20)+'...</span></td>'
          +'<td>'+fmtPrice(s.price_usd)+'</td>'
          +'<td>'+fmtUsd(s.market_cap)+'</td>'
          +'<td>'+fmtUsd(s.liquidity_usd)+'</td>'
          +'<td>'+riskDots(s.risk_score||0)+' '+(s.risk_score||0)+'</td>'
          +'<td>'+badge(s.verdict)+'</td>'
          +'<td>'+(s.buyers||0)+' wallets</td>'
          +'<td>'+timeSince(s.scanned_at)+'</td></tr>';
      }).join('');
    } else {
      st.innerHTML = '<tr><td colspan="8" class="empty">No scans yet — run quick_scan.py</td></tr>';
    }

    // History
    let ht = document.getElementById('history_table');
    if(summary.recent_trades && summary.recent_trades.length > 0){
      ht.innerHTML = summary.recent_trades.map(t => {
        let cls = t.pnl_pct >= 0 ? 'positive' : 'negative';
        return '<tr><td><span class="token-name">'+(t.symbol||'???')+'</span></td>'
          +'<td class="'+cls+'">'+(t.pnl_pct>=0?'+':'')+t.pnl_pct+'%</td>'
          +'<td class="'+cls+'">'+(t.pnl_sol>=0?'+':'')+fmt(t.pnl_sol)+' SOL</td>'
          +'<td>'+(t.reason||'')+'</td>'
          +'<td>'+timeSince(t.time)+'</td></tr>';
      }).join('');
    } else {
      ht.innerHTML = '<tr><td colspan="5" class="empty">No trade history yet</td></tr>';
    }
  } catch(e){
    document.getElementById('status').textContent = 'Error: ' + e.message;
  }
}

loadData();
setInterval(loadData, 15000);  // Auto-refresh every 15s
</script>
</body>
</html>"""


class DashboardHandler(SimpleHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        
        if parsed.path == "/" or parsed.path == "/index.html":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(HTML_TEMPLATE.encode())
            return
        
        if parsed.path == "/api/summary":
            self.send_json(self.get_summary())
            return
        
        if parsed.path == "/api/scans":
            self.send_json(self.get_scans())
            return
        
        if parsed.path == "/api/wallets":
            self.send_json(self.get_wallets_info())
            return
        
        if parsed.path == "/api/trades":
            self.send_json(self.load_json(TRADES_FILE, {}))
            return
        
        self.send_response(404)
        self.end_headers()
    
    def send_json(self, data):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())
    
    def load_json(self, path, default=None):
        try:
            with open(path) as f:
                return json.load(f)
        except:
            return default or {}
    
    def get_summary(self):
        trades = self.load_json(TRADES_FILE, {"open": [], "closed": [], "history": []})
        balance = self.load_json(BALANCE_FILE, {"sol": 0, "usd": 0})
        scans = self.load_json(SCAN_FILE, [])
        
        open_pos = trades.get("open", [])
        history = trades.get("history", [])
        
        total_invested = sum(p.get("sol_amount", 0) for p in open_pos)
        total_taken = sum(p.get("total_sol_taken", 0) for p in open_pos)
        
        wins = [h for h in history if h.get("pnl_pct", 0) > 0]
        losses = [h for h in history if h.get("pnl_pct", 0) <= 0]
        total_pnl = sum(h.get("pnl_sol", 0) for h in history)
        win_rate = (len(wins) / len(history) * 100) if history else 0
        
        last_scan_time = scans[-1].get("scanned_at", "") if scans else ""
        
        return {
            "balance_sol": balance.get("sol", 0),
            "balance_usd": balance.get("usd", 0),
            "open_positions": len(open_pos),
            "open_positions_data": open_pos,
            "total_invested_sol": round(total_invested, 4),
            "total_taken_sol": round(total_taken, 4),
            "total_trades": len(history),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": round(win_rate, 1),
            "total_pnl_sol": round(total_pnl, 4),
            "recent_trades": history[-10:][::-1],
            "last_scan": timeSince(last_scan_time) if last_scan_time else "Never",
        }
    
    def get_scans(self):
        return self.load_json(SCAN_FILE, [])
    
    def get_wallets_info(self):
        wallets = self.load_json(WALLETS_FILE, [])
        active = sum(1 for w in wallets if w.get("alerts_on", True))
        return {"count": len(wallets), "active": active}
    
    def log_message(self, format, *args):
        pass  # Suppress request logs


def timeSince(ts):
    if not ts:
        return "--"
    try:
        d = datetime.fromisoformat(ts) if isinstance(ts, str) else datetime.fromtimestamp(ts)
        s = int((datetime.now() - d).total_seconds())
        if s < 60: return f"{s}s ago"
        if s < 3600: return f"{s//60}m ago"
        if s < 86400: return f"{s//3600}h ago"
        return f"{s//86400}d ago"
    except:
        return "--"


if __name__ == "__main__":
    port = 8899
    print(f"🚀 Dashboard starting on http://0.0.0.0:{port}")
    print(f"   Press Ctrl+C to stop")
    server = HTTPServer(("0.0.0.0", port), DashboardHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n👋 Dashboard stopped")
        server.shutdown()
