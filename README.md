# 🤖 Solana Memecoin Sniper Bot

![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat&logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)
![Solana](https://img.shields.io/badge/Solana-Mainnet-9945FF?style=flat&logo=solana&logoColor=white)
![Jupiter](https://img.shields.io/badge/Jupiter-DEX-00C2FF?style=flat&logo=data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMjQiIGhlaWdodD0iMjQiIHZpZXdCb3g9IjAgMCAyNCAyNCIgZmlsbD0ibm9uZSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj48Y2lyY2xlIGN4PSIxMiIgY3k9IjEyIiByPSIxMiIgZmlsbD0id2hpdGUiLz48L3N2Zz4=)
![Status](https://img.shields.io/badge/Status-Active-brightgreen)

**Auto-scan 98 sniper wallets → deep risk analysis → auto-buy via Jupiter Aggregator → live dashboard.**

A fully automated Solana memecoin trading bot that monitors tracked wallet addresses, analyzes new token purchases in real-time, calculates conviction scores, and executes buys via Jupiter Swap when tokens pass risk filters. Features a live web dashboard for monitoring all activity.

---

## ⚠️ Disclaimer

> **This bot trades real money on Solana mainnet. Use at your own risk. Cryptocurrency trading involves significant financial risk. The authors are not responsible for any losses. Always start with small amounts you can afford to lose.**

---

## 📸 Dashboard Preview

![Dashboard](assets/dashboard-preview.png)

Dark-themed live dashboard showing:
- 💰 **Wallet Balance** (SOL + USD)
- 📊 **Open Positions** with real-time P&L
- 🔍 **Recent Token Scans** with risk scores & verdicts
- 📜 **Trade History** with win/loss tracking
- 📡 **Tracking Status** for all 98 wallets

**Auto-refreshes every 15 seconds. Served via Cloudflare Tunnel for public access.**

---

## 🏗️ Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| **Blockchain RPC** | [Helius](https://helius.dev) | Solana mainnet RPC for wallet monitoring, transaction history, balance checks |
| **DEX Aggregator** | [Jupiter API v1](https://jup.ag) | Token swaps, price quotes, route optimization |
| **Token Data** | [DexScreener API](https://dexscreener.com) | Price, market cap, liquidity, volume, pair data |
| **Price Feed** | [CoinGecko API](https://coingecko.com) | SOL/USD price for balance conversion |
| **Language** | Python 3.11 | Core logic, all scripts |
| **Solana SDK** | [solders](https://github.com/michaelhly/solders) | Transaction signing, keypair management, Solana primitives |
| **HTTP Client** | requests | API calls to Helius, Jupiter, DexScreener, CoinGecko |
| **Dashboard** | Python built-in `http.server` | Zero-dependency web server with embedded HTML/CSS/JS |
| **Scheduling** | Cron (via [Hermes Agent](https://github.com/nousresearch/hermes-agent)) | Automated scanning every 10 minutes |
| **Tunneling** | [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/) | Public HTTPS access to local dashboard |
| **Deployment** | Linux VPS | Always-on server execution |

---

## 🚀 Features

### 1. Wallet Monitoring (98 Sniper Wallets)
- Tracks 98 curated Solana wallet addresses known for early memecoin picks
- Scans recent transactions via Helius API every 10 minutes
- Detects new token purchases across all tracked wallets
- Flags tokens bought by multiple wallets simultaneously

### 2. Deep Token Analysis
For each detected token, the bot performs:
- **Liquidity analysis** — Pool liquidity in USD
- **Market cap check** — Current MC / FDV
- **Volume analysis** — 24h trading volume
- **Age assessment** — Time since token creation
- **Price impact** — Real-time Jupiter quote to measure slippage
- **Risk scoring** (0-100) — Composite score based on all factors
- **Conviction scoring** (0-100) — Strength of buy signal

### 3. Risk Management System

#### Position Sizing (Conviction-Based)
| Conviction | Position Size | When |
|-----------|--------------|------|
| 🔴 Low (0-33) | 10% of balance | Uncertain signals |
| 🟡 Medium (34-66) | 15% of balance | Decent signals |
| 🟢 High (67-100) | 20% of balance | Strong multi-wallet buys |

#### Auto-Buy Filters
Bot only buys when ALL conditions are met:
- Risk score < 50
- Conviction ≥ 35
- Liquidity ≥ $3,000
- Price impact ≤ 8%
- Max 8 concurrent positions

#### Stop Loss & Take Profit
- **Stop Loss:** -40% from entry
- **Take Profit (MC ≤ $20K):** +100% ladder
  - At +100%: sell 50% (recover initial)
  - At +100% from last TP: sell 50% of remaining
  - Continue halving on each +100% milestone
- **Take Profit (MC > $20K, low conviction):** +50% early exit
  - Sell 50% at +50%, then half each +50%
- **Take Profit (MC > $20K, high conviction):** Same +100% ladder

### 4. Auto-Buy Engine
- Executes buy via Jupiter Swap API automatically
- Records every trade in `trades.json`
- Updates wallet balance after each trade
- Sends notification with TX hash + Solscan link

### 5. Live Dashboard
- Dark-themed, responsive web UI
- Zero external dependencies (pure HTML/CSS/JS embedded in Python)
- Auto-refreshes data every 15 seconds
- Sections: Balance, Open Positions, Scan History, Trade History
- Cloudflare Tunnel for public HTTPS access

### 6. Notification System
- Sends trade notifications to Telegram via Hermes Agent cron
- Includes token info, risk score, conviction, TX link
- Skipped tokens also reported with skip reasons

---

## 📁 Project Structure

```
solana-memecoin-bot/
├── README.md                    # This file
├── .env.example                 # Environment variables template
├── .gitignore                   # Git ignore rules
├── requirements.txt             # Python dependencies
│
├── scripts/
│   ├── auto_buy.py              # 🎯 Main engine: scan → analyze → auto-buy → notify
│   ├── auto_scan.py             # 📡 Cron scanner (notify-only, no trading)
│   ├── dashboard.py             # 🖥️ Web dashboard server (port 8899)
│   ├── jupiter_swap.py          # 💱 Jupiter Aggregator v1 integration
│   ├── trade_manager.py         # 📊 Position tracking, TP/SL logic
│   ├── token_analyzer.py        # 🔬 Deep token analysis (risk + conviction)
│   ├── signal_generator.py      # 📢 Signal generator (original notify-only)
│   ├── quick_scan.py            # ⚡ One-shot manual scan
│   └── wallet_monitor.py        # 👀 Wallet balance monitor
│
├── config/
│   ├── settings.py              # ⚙️ All configuration (reads from .env)
│   ├── wallets.json             # 📋 98 tracked sniper wallets
│   └── trading_wallet.json      # 🔐 Trading wallet (NOT committed)
│
└── data/
    ├── balance.json             # 💰 Current wallet balance
    ├── scan_history.json        # 📜 Token scan history
    └── trades.json              # 📈 Open + closed positions
```

---

## ⚡ Quick Start

### 1. Clone & Install

```bash
git clone https://github.com/arifkurniawan200/solana-memecoin-bot.git
cd solana-memecoin-bot

# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install requests base58 solders

# Copy environment template
cp .env.example .env
```

### 2. Configure

```bash
# Edit .env with your values
nano .env
```

Required:
- `HELIUS_API_KEY` — Get from [helius.dev](https://helius.dev)
- `HELIUS_RPC_URL` — Your Helius RPC endpoint

Optional:
- `WALLET_CONFIG_PATH` — Path to wallet JSON (bot can generate one)

### 3. Generate Trading Wallet

```python
from solders.keypair import Keypair
import json

kp = Keypair()
wallet = {
    "public_key": str(kp.pubkey()),
    "secret_key": list(kp.to_bytes()),
    "created": "2026-05-30"
}

with open("config/trading_wallet.json", "w") as f:
    json.dump(wallet, f, indent=2)

print(f"Wallet created: {kp.pubkey()}")
print("Fund this wallet with SOL before trading!")
```

### 4. Start Dashboard

```bash
cd scripts
python3 dashboard.py
# Dashboard running at http://localhost:8899
```

### 5. Start Auto-Scanner

```bash
# One-shot scan
cd scripts
python3 auto_buy.py

# Or set up cron (every 10 minutes)
# */10 * * * * cd /path/to/scripts && /path/to/venv/bin/python3 auto_buy.py >> /path/to/logs/bot.log 2>&1
```

### 6. (Optional) Public Dashboard via Cloudflare

```bash
# Install cloudflared
curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -o cloudflared
chmod +x cloudflared

# Start tunnel
./cloudflared tunnel --url http://localhost:8899
```

---

## 🔧 Commands

### Via CLI

```bash
# Check balance
python3 jupiter_swap.py balance

# Get quote (no trade)
python3 jupiter_swap.py quote <TOKEN_MINT> <SOL_AMOUNT>

# Buy token
python3 jupiter_swap.py buy <TOKEN_MINT> <SOL_AMOUNT> --slippage 70

# Sell token (100%)
python3 jupiter_swap.py sell <TOKEN_MINT>

# Sell partial (50%)
python3 jupiter_swap.py sell <TOKEN_MINT> 50

# Manual scan
python3 quick_scan.py --top 5 --wallets 15

# Full auto-scan + buy
python3 auto_buy.py
```

### Via Telegram (if connected to Hermes Agent)

```
balance          — Check wallet balance
positions        — View open positions
sell <token>     — Sell a position
```

---

## 📊 Risk Scoring Algorithm

The bot calculates risk on a 0-100 scale:

| Factor | Condition | Risk Impact |
|--------|-----------|-------------|
| Liquidity | < $1,000 | +30 |
| Liquidity | < $5,000 | +15 |
| Market Cap | < $5,000 | +10 |
| Age | < 3 minutes | +15 |
| Price Impact | > 5% | +20 |
| Price Impact | > 2% | +10 |
| Volume | < $1,000 | +10 |
| Volume | > $100,000 | -5 |

**Verdicts:**
- ✅ **LOOKS GOOD** — Risk < 30
- ⚡ **MODERATE** — Risk 30-59
- ❌ **SKIP** — Risk ≥ 60

---

## 📊 Conviction Scoring

Conviction starts at 50 and adjusts:

| Factor | Condition | Conviction Impact |
|--------|-----------|-------------------|
| Liquidity | > $10,000 | +10 |
| Liquidity | > $50,000 | +5 |
| Market Cap | $50K-$500K | +10 (sweet spot) |
| Age | 10min-4h | +10 |
| Volume | > $50,000 | +5 |
| Price Impact | < 1% | +10 |
| Risk Score | < 20 | +10 |
| Risk Score | > 50 | -20 |

---

## 🔐 Security Notes

- **NEVER commit `trading_wallet.json`** — contains your private key
- **NEVER commit `.env`** — contains API keys
- **Use `.gitignore`** — included in this repo
- **Rotate API keys** if they're ever exposed
- **Use a dedicated trading wallet** — don't use your main wallet
- **Start small** — test with minimal SOL before going big

---

## 🛠️ Built With

- [Helius](https://helius.dev) — Solana RPC & indexing
- [Jupiter](https://jup.ag) — DEX aggregation
- [DexScreener](https://dexscreener.com) — Token data
- [solders](https://github.com/michaelhly/solders) — Solana SDK for Python
- [Hermes Agent](https://github.com/nousresearch/hermes-agent) — AI agent framework for automation

---

## 📝 License

MIT License — Use at your own risk.

---

## 👤 Author

**Arif Kurniawan** — [GitHub](https://github.com/arifkurniawan200)
