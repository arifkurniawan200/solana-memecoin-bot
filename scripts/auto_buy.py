import os
#!/usr/bin/env python3
"""
Auto-Buy Scanner - Scans wallets, auto-buys if risk/conviction pass, notifies.
Silent when nothing new. Loud when a trade is executed.
"""
import json, sys, os, time, requests, traceback
from datetime import datetime

sys.path.insert(0, "/home/ubuntu/solana-memecoin-bot/scripts")

from jupiter_swap import buy, get_token_price, get_sol_balance, load_wallet
from trade_manager import open_position, load_trades

HELIUS_API = "https://api.helius.xyz"
API_KEY = os.getenv("HELIUS_API_KEY", "YOUR_KEY")
CONFIG = os.getenv("WALLETS_PATH", str(os.path.dirname(__file__).strip("/scripts") + "/config/wallets.json"))
SCAN_FILE = os.getenv("SCAN_HISTORY", str(os.path.dirname(__file__).strip("/scripts") + "/data/scan_history.json"))
BALANCE_FILE = os.getenv("BALANCE_FILE", str(os.path.dirname(__file__).strip("/scripts") + "/data/balance.json"))
TRADES_FILE = os.getenv("TRADES_FILE", str(os.path.dirname(__file__).strip("/scripts") + "/data/trades.json"))
SOL_MINT = "So11111111111111111111111111111111111111112"
JUPITER_API = "https://api.jup.ag/swap/v1"

# Auto-buy filters
MAX_RISK = 50
MIN_CONVICTION = 35
MIN_LIQUIDITY = 3000
MAX_CONCURRENT = 8
MAX_PRICE_IMPACT = 8
SLIPPAGE_BPS = 700


def load_json(path, default=None):
    try:
        with open(path) as f:
            return json.load(f)
    except:
        return default if default is not None else {}


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def load_wallets():
    return [w for w in load_json(CONFIG, []) if w.get("alerts_on", True)]


def load_seen():
    try:
        with open(SCAN_FILE) as f:
            return set(s["mint"] for s in json.load(f)[-200:])
    except:
        return set()


def get_open_mints():
    trades = load_json(TRADES_FILE, {"open": []})
    return set(p["mint"] for p in trades.get("open", []))


def get_wallet_txns(address, limit=3):
    try:
        r = requests.get(f"{HELIUS_API}/v0/addresses/{address}/transactions?api-key={API_KEY}&limit={limit}", timeout=15)
        return r.json() if r.status_code == 200 else []
    except:
        return []


def deep_analyze(mint):
    try:
        r = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{mint}", timeout=10)
        pairs = r.json().get("pairs", [])
        if not pairs:
            return None
        p = pairs[0]

        liq = p.get("liquidity", {}).get("usd", 0)
        mc = p.get("marketCap", 0) or p.get("fdv", 0)
        price = float(p.get("priceUsd", 0) or 0)
        vol = p.get("volume", {}).get("h24", 0)
        age_h = (time.time() * 1000 - p.get("pairCreatedAt", 0)) / 3600000

        try:
            rq = requests.get(f"{JUPITER_API}/quote", params={
                "inputMint": SOL_MINT, "outputMint": mint,
                "amount": str(int(0.01 * 1e9)), "slippageBps": 500, "swapMode": "ExactIn"
            }, timeout=10)
            price_impact = float(rq.json().get("priceImpactPct", 999)) if rq.status_code == 200 else 999
        except:
            price_impact = 999

        risk = 0
        flags = []
        if liq < 1000: risk += 30; flags.append("Very low liq")
        elif liq < 5000: risk += 15; flags.append("Low liq")
        if mc < 5000: risk += 10; flags.append("Tiny MC")
        if age_h < 0.05: risk += 15; flags.append("Just created")
        if price_impact > 5: risk += 20; flags.append("High impact")
        elif price_impact > 2: risk += 10
        if vol < 1000: risk += 10; flags.append("Low vol")
        risk = max(0, min(100, risk))

        conviction = 50
        if liq > 10000: conviction += 10
        if liq > 50000: conviction += 5
        if 50000 < mc < 500000: conviction += 10
        if 0.15 < age_h < 4: conviction += 10
        if vol > 50000: conviction += 5
        if price_impact < 1: conviction += 10
        if risk < 20: conviction += 10
        elif risk > 50: conviction -= 20
        conviction = max(0, min(100, conviction))

        return {
            "symbol": p.get("baseToken", {}).get("symbol", "???"),
            "name": p.get("baseToken", {}).get("name", ""),
            "mint": mint, "price": price, "mc": mc, "liq": liq,
            "vol_24h": vol, "age_h": round(age_h, 1),
            "risk": risk, "conviction": conviction, "flags": flags,
            "price_impact": round(price_impact, 2),
        }
    except:
        return None


def calculate_position(conviction, sol_balance):
    if conviction >= 67: return round(sol_balance * 0.20, 4)
    elif conviction >= 34: return round(sol_balance * 0.15, 4)
    else: return round(sol_balance * 0.10, 4)


def update_balance():
    kp = load_wallet()
    lamports = get_sol_balance(kp.pubkey())
    sol = lamports / 1e9
    try:
        r = requests.get("https://api.coingecko.com/api/v3/simple/price?ids=solana&vs_currencies=usd", timeout=10)
        sol_price = r.json()["solana"]["usd"]
    except:
        sol_price = 0
    bal = {"sol": round(sol, 6), "usd": round(sol * sol_price, 2), "sol_price": sol_price, "last_updated": datetime.now().isoformat()}
    save_json(BALANCE_FILE, bal)
    return bal


def main():
    wallets = load_wallets()
    seen = load_seen()
    open_mints = get_open_mints()

    balance = update_balance()
    sol_balance = balance["sol"]

    open_count = len(open_mints)
    if open_count >= MAX_CONCURRENT:
        return

    buys = {}
    for w in wallets[:15]:
        txns = get_wallet_txns(w["address"], 3)
        for tx in txns:
            if tx.get("err"):
                continue
            for t in tx.get("tokenTransfers", []):
                mint = t.get("mint", "")
                if mint == SOL_MINT or not mint or mint in seen or mint in open_mints:
                    continue
                if t.get("toUserAccount") == w["address"] and t.get("tokenAmount", 0) > 0:
                    buys.setdefault(mint, []).append(w["label"])
        time.sleep(0.15)

    if not buys:
        return

    history = load_json(SCAN_FILE, [])
    notifications = []

    for mint, labels in sorted(buys.items(), key=lambda x: len(x[1]), reverse=True)[:5]:
        info = deep_analyze(mint)
        if not info:
            continue

        unique_buyers = list(set(labels))
        info["buyers"] = len(unique_buyers)
        info["buyer_labels"] = unique_buyers
        info["scanned_at"] = datetime.now().isoformat()
        history.append(info)

        should_buy = (
            info["risk"] < MAX_RISK and
            info["conviction"] >= MIN_CONVICTION and
            info["liq"] >= MIN_LIQUIDITY and
            info["price_impact"] <= MAX_PRICE_IMPACT
        )

        if not should_buy:
            reason = []
            if info["risk"] >= MAX_RISK: reason.append(f"Risk {info['risk']}")
            if info["conviction"] < MIN_CONVICTION: reason.append(f"Conv {info['conviction']}")
            if info["liq"] < MIN_LIQUIDITY: reason.append(f"Liq ${info['liq']:.0f}")
            if info["price_impact"] > MAX_PRICE_IMPACT: reason.append(f"Impact {info['price_impact']}%")
            notifications.append(
                f"⏭️ **{info['symbol']}** — SKIPPED\n"
                f"   Risk: {info['risk']} | Conv: {info['conviction']} | Liq: ${info['liq']:,.0f}\n"
                f"   Reason: {', '.join(reason)}"
            )
            continue

        position_sol = calculate_position(info["conviction"], sol_balance)
        if position_sol < 0.001:
            notifications.append(f"⚠️ {info['symbol']} — balance too low")
            continue

        if position_sol > sol_balance * 0.9:
            notifications.append(f"⚠️ {info['symbol']} — insufficient balance ({sol_balance:.4f} SOL)")
            continue

        if info["mc"] > 20000 and info["conviction"] < 50:
            tp_strat = "TP +50% (low conv, MC>$20K)"
        else:
            tp_strat = "TP +100% ladder"

        try:
            result = buy(mint, position_sol, SLIPPAGE_BPS)
            if result and result.get("success"):
                pos = open_position(
                    mint=mint, symbol=info["symbol"],
                    entry_price=info["price"], sol_amount=position_sol,
                    conviction=info["conviction"],
                    token_data={"mc": info["mc"], "liq": info["liq"], "buyers": unique_buyers, "risk": info["risk"]},
                )
                # Update balance after spend
                sol_balance -= position_sol

                mc_label = f"${info['mc']/1000:.1f}K" if info['mc'] < 1000000 else f"${info['mc']/1000000:.1f}M"

                notifications.append(
                    f"🟢 **BUY {info['symbol']}** — EXECUTED!\n"
                    f"   💰 Spent: {position_sol} SOL\n"
                    f"   📊 MC: {mc_label} | Liq: ${info['liq']:,.0f}\n"
                    f"   🎯 Risk: {info['risk']}/100 | Conv: {info['conviction']}\n"
                    f"   👥 Buyers: {', '.join(unique_buyers[:4])}\n"
                    f"   📐 {tp_strat} | 🛑 SL: -40%\n"
                    f"   🔗 https://solscan.io/tx/{result['tx']}"
                )
                sol_balance -= position_sol
            else:
                notifications.append(f"❌ **{info['symbol']}** — BUY FAILED (swap error)")
        except Exception as e:
            notifications.append(f"❌ **{info['symbol']}** — BUY ERROR: {str(e)[:100]}")
            traceback.print_exc()

    save_json(SCAN_FILE, history[-200:])
    update_balance()

    if notifications:
        msg = "🤖 **AUTO-SCAN REPORT**\n"
        msg += f"⏰ {datetime.now().strftime('%H:%M:%S')}\n"
        msg += f"💳 Balance: {sol_balance:.4f} SOL\n\n"
        msg += "\n\n".join(notifications)
        msg += f"\n\n🔗 Dashboard: https://weather-widely-whole-king.trycloudflare.com"
        print(msg)


if __name__ == "__main__":
    main()
