import os
#!/usr/bin/env python3
"""
Signal Generator - Scans wallets and generates BUY signals with conviction-based sizing.
Called by cron; outputs formatted Telegram message when good tokens found.
Silent when nothing interesting.
"""
import json, sys, os, time, requests
from datetime import datetime

sys.path.insert(0, "/home/ubuntu/solana-memecoin-bot/scripts")

API_KEY = os.getenv("HELIUS_API_KEY", "YOUR_KEY")
HELIUS_API = "https://api.helius.xyz"
CONFIG = os.getenv("WALLETS_PATH", str(os.path.dirname(__file__).strip("/scripts") + "/config/wallets.json"))
SCAN_FILE = os.getenv("SCAN_HISTORY", str(os.path.dirname(__file__).strip("/scripts") + "/data/scan_history.json"))
BALANCE_FILE = os.getenv("BALANCE_FILE", str(os.path.dirname(__file__).strip("/scripts") + "/data/balance.json"))
SOL_MINT = "So11111111111111111111111111111111111111112"
JUPITER_API = "https://api.jup.ag/swap/v1"


def load_json(path, default=None):
    try:
        with open(path) as f:
            return json.load(f)
    except:
        return default if default is not None else {}


def load_wallets():
    return [w for w in load_json(CONFIG, []) if w.get("alerts_on", True)]


def load_seen():
    try:
        with open(SCAN_FILE) as f:
            return set(s["mint"] for s in json.load(f)[-200:])
    except:
        return set()


def get_wallet_txns(address, limit=3):
    try:
        r = requests.get(f"{HELIUS_API}/v0/addresses/{address}/transactions?api-key={API_KEY}&limit={limit}", timeout=15)
        return r.json() if r.status_code == 200 else []
    except:
        return []


def deep_analyze(mint):
    """Full token analysis via DexScreener + Jupiter."""
    try:
        r = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{mint}", timeout=10)
        data = r.json()
        pairs = data.get("pairs", [])
        if not pairs:
            return None
        p = pairs[0]
        
        liq = p.get("liquidity", {}).get("usd", 0)
        mc = p.get("marketCap", 0) or p.get("fdv", 0)
        price = float(p.get("priceUsd", 0) or 0)
        vol = p.get("volume", {}).get("h24", 0)
        age_ms = time.time() * 1000 - p.get("pairCreatedAt", 0)
        age_h = age_ms / 3600000
        
        # Get Jupiter quote to verify liquidity (0.01 SOL test)
        test_amount = int(0.01 * 1e9)
        try:
            rq = requests.get(f"{JUPITER_API}/quote", params={
                "inputMint": SOL_MINT, "outputMint": mint,
                "amount": str(test_amount), "slippageBps": 500, "swapMode": "ExactIn"
            }, timeout=10)
            jup_quote = rq.json() if rq.status_code == 200 else {}
            price_impact = float(jup_quote.get("priceImpactPct", 999))
        except:
            price_impact = 999
        
        # Risk scoring
        risk = 0
        flags = []
        
        if liq < 1000: risk += 30; flags.append("🔴 Very low liquidity")
        elif liq < 5000: risk += 15; flags.append("🟡 Low liquidity")
        elif liq < 10000: risk += 5
        
        if mc < 5000: risk += 10; flags.append("🔴 Tiny MC")
        elif mc > 500000: risk -= 5
        
        if age_h < 0.05: risk += 15; flags.append("🟡 Just created (<3min)")
        elif age_h < 0.25: risk += 5
        
        if price_impact > 5: risk += 20; flags.append("🔴 High price impact")
        elif price_impact > 2: risk += 10; flags.append("🟡 Price impact")
        
        if vol < 1000: risk += 10; flags.append("🟡 Low volume")
        elif vol > 50000: risk -= 5
        
        risk = max(0, min(100, risk))
        
        # Conviction scoring
        conviction = 50  # base
        
        if liq > 10000: conviction += 10
        if liq > 50000: conviction += 5
        if mc > 50000 and mc < 500000: conviction += 10  # sweet spot
        if age_h > 0.15 and age_h < 4: conviction += 10  # not too new, not too old
        if vol > 50000: conviction += 5
        if price_impact < 1: conviction += 10
        if risk < 20: conviction += 10
        elif risk > 50: conviction -= 20
        
        conviction = max(0, min(100, conviction))
        
        verdict = "✅ LOOKS GOOD" if risk < 30 else "⚠️ MODERATE" if risk < 60 else "❌ SKIP"
        
        return {
            "symbol": p.get("baseToken", {}).get("symbol", "???"),
            "name": p.get("baseToken", {}).get("name", ""),
            "mint": mint,
            "price": price,
            "mc": mc,
            "liq": liq,
            "vol_24h": vol,
            "age_h": round(age_h, 1),
            "risk": risk,
            "conviction": conviction,
            "verdict": verdict,
            "flags": flags,
            "price_impact": round(price_impact, 2),
        }
    except Exception as e:
        return None


def calculate_position(conviction, sol_balance):
    """Position size based on Arif's rules."""
    if conviction >= 67:
        pct = 0.20  # high conviction
    elif conviction >= 34:
        pct = 0.15  # medium
    else:
        pct = 0.10  # low
    return round(sol_balance * pct, 4)


def main():
    wallets = load_wallets()
    seen = load_seen()
    balance_data = load_json(BALANCE_FILE, {"sol": 0})
    sol_balance = balance_data.get("sol", 0)
    
    # Scan for new buys
    buys = {}
    for w in wallets[:10]:
        txns = get_wallet_txns(w["address"], 3)
        for tx in txns:
            if tx.get("err"):
                continue
            for t in tx.get("tokenTransfers", []):
                mint = t.get("mint", "")
                if mint == SOL_MINT or not mint or mint in seen:
                    continue
                if t.get("toUserAccount") == w["address"] and t.get("tokenAmount", 0) > 0:
                    buys.setdefault(mint, []).append(w["label"])
        time.sleep(0.15)
    
    if not buys:
        return  # Silent
    
    # Analyze and filter
    signals = []
    history = load_json(SCAN_FILE, [])
    
    for mint, labels in sorted(buys.items(), key=lambda x: len(x[1]), reverse=True)[:5]:
        info = deep_analyze(mint)
        if not info:
            continue
        
        unique_buyers = list(set(labels))
        info["buyers"] = len(unique_buyers)
        info["buyer_labels"] = unique_buyers
        info["scanned_at"] = datetime.now().isoformat()
        
        # Save to history
        history.append(info)
        
        # Only signal if risk < 60
        if info["risk"] < 60:
            position_size = calculate_position(info["conviction"], sol_balance)
            mc_label = f"${info['mc']/1000:.1f}K" if info['mc'] < 1000000 else f"${info['mc']/1000000:.1f}M"
            
            # TP strategy based on MC + conviction
            if info["mc"] > 20000 and info["conviction"] < 50:
                tp_strategy = "TP +50% (low conv, MC>$20K)"
            else:
                tp_strategy = "TP +100% ladder"
            
            signals.append({
                "info": info,
                "position_size": position_size,
                "mc_label": mc_label,
                "tp_strategy": tp_strategy,
            })
    
    # Save scan history
    os.makedirs(os.path.dirname(SCAN_FILE), exist_ok=True)
    with open(SCAN_FILE, "w") as f:
        json.dump(history[-200:], f, indent=2)
    
    if not signals:
        return  # All tokens failed filter
    
    # Generate message
    lines = ["🚨 **SIGNAL BARU!** Wallet terdeteksi beli token baru\n"]
    
    for i, sig in enumerate(signals):
        info = sig["info"]
        emoji = "🟢" if info["risk"] < 30 else "🟡" if info["risk"] < 60 else "🔴"
        
        lines.append(f"{'━'*35}")
        lines.append(f"{emoji} **{info['symbol']}** — {info['verdict']}")
        lines.append(f"")
        lines.append(f"💰 Price: ${info['price']:.8f}")
        lines.append(f"📊 MC: {sig['mc_label']} | Liq: ${info['liq']:,.0f}")
        lines.append(f"📈 Vol 24h: ${info['vol_24h']:,.0f}")
        lines.append(f"⏰ Age: {info['age_h']}h")
        lines.append(f"🎯 Risk: **{info['risk']}/100** | Conviction: **{info['conviction']}**")
        lines.append(f"👥 Buyers: {', '.join(info['buyer_labels'][:4])}")
        lines.append(f"💧 Price Impact: {info['price_impact']}%")
        
        if info["flags"]:
            lines.append(f"⚠️ {' · '.join(info['flags'])}")
        
        lines.append(f"")
        lines.append(f"📐 **Recommended:** {sig['position_size']} SOL ({'20%' if info['conviction']>=67 else '15%' if info['conviction']>=34 else '10%'} of balance)")
        lines.append(f"🎯 {sig['tp_strategy']} | 🛑 SL: -40%")
        lines.append(f"")
        lines.append(f"✅ Reply: **buy {info['symbol'].lower()} {sig['position_size']}**")
        lines.append(f"📋 Mint: `{info['mint']}`")
    
    lines.append(f"{'━'*35}")
    lines.append(f"💳 Balance: {sol_balance:.4f} SOL")
    
    print("\n".join(lines))


if __name__ == "__main__":
    main()
