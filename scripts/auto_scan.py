import os
#!/usr/bin/env python3
"""
Auto-scan cron script - Scans top wallets and outputs a summary for Hermes to deliver.
Quiet when nothing new. Loud when interesting tokens found.
"""
import json, sys, os, time
from datetime import datetime

sys.path.insert(0, "/home/ubuntu/solana-memecoin-bot/scripts")

import requests

HELIUS_API = "https://api.helius.xyz"
API_KEY = os.getenv("HELIUS_API_KEY", "YOUR_KEY")
CONFIG = os.getenv("WALLETS_PATH", str(os.path.dirname(__file__).strip("/scripts") + "/config/wallets.json"))
SCAN_FILE = os.getenv("SCAN_HISTORY", str(os.path.dirname(__file__).strip("/scripts") + "/data/scan_history.json"))
SOL_MINT = "So11111111111111111111111111111111111111112"

def load_wallets():
    with open(CONFIG) as f:
        wallets = json.load(f)
    return [w for w in wallets if w.get("alerts_on", True)]

def load_seen():
    try:
        with open(SCAN_FILE) as f:
            scans = json.load(f)
        return set(s["mint"] for s in scans[-100:])
    except:
        return set()

def get_wallet_txns(address, limit=3):
    try:
        url = f"{HELIUS_API}/v0/addresses/{address}/transactions?api-key={API_KEY}&limit={limit}"
        r = requests.get(url, timeout=15)
        return r.json() if r.status_code == 200 else []
    except:
        return []

def quick_risk(mint):
    """Quick risk check via DexScreener."""
    try:
        r = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{mint}", timeout=10)
        data = r.json()
        pairs = data.get("pairs", [])
        if not pairs:
            return None
        p = pairs[0]
        liq = p.get("liquidity", {}).get("usd", 0)
        mc = p.get("marketCap", 0) or p.get("fdv", 0)
        price = p.get("priceUsd", 0)
        age_ms = time.time() * 1000 - p.get("pairCreatedAt", 0)
        age_h = age_ms / 3600000
        
        risk = 0
        flags = []
        if liq < 5000: risk += 25; flags.append("Low liq")
        if liq < 1000: risk += 25; flags.append("Very low liq")
        if age_h < 0.1: risk += 15; flags.append("Just created")
        if age_h > 72: risk -= 5
        
        vol = p.get("volume", {}).get("h24", 0)
        if vol > 100000: risk -= 5
        if vol < 1000: risk += 10; flags.append("Low volume")
        
        risk = max(0, min(100, risk))
        
        verdict = "✅ GOOD" if risk < 30 else "⚠️ MODERATE" if risk < 60 else "❌ SKIP"
        
        return {
            "symbol": p.get("baseToken", {}).get("symbol", "???"),
            "price": float(price) if price else 0,
            "mc": mc,
            "liq": liq,
            "risk": risk,
            "verdict": verdict,
            "flags": flags,
            "age_h": round(age_h, 1),
        }
    except:
        return None

def main():
    wallets = load_wallets()
    seen = load_seen()
    
    buys = {}
    for w in wallets[:10]:
        txns = get_wallet_txns(w["address"], 3)
        for tx in txns:
            if tx.get("err") is not None:
                continue
            for t in tx.get("tokenTransfers", []):
                mint = t.get("mint", "")
                if mint == SOL_MINT or not mint or mint in seen:
                    continue
                if t.get("toUserAccount") == w["address"] and t.get("tokenAmount", 0) > 0:
                    buys.setdefault(mint, []).append(w["label"])
        time.sleep(0.15)
    
    if not buys:
        # Silent — no output means no message
        return
    
    # Found new tokens — analyze and report
    lines = ["🔍 **New tokens detected by tracked wallets!**\n"]
    
    history = []
    try:
        with open(SCAN_FILE) as f:
            history = json.load(f)
    except:
        pass
    
    for mint, labels in sorted(buys.items(), key=lambda x: len(x[1]), reverse=True)[:5]:
        info = quick_risk(mint)
        if not info:
            continue
        
        unique = list(set(labels))
        lines.append(
            f"**{info['symbol']}** {info['verdict']}\n"
            f"  💰 ${info['price']:.8f} | MC ${info['mc']:,.0f} | Liq ${info['liq']:,.0f}\n"
            f"  ⏰ {info['age_h']}h old | Risk: {info['risk']}/100\n"
            f"  👥 Bought by: {', '.join(unique[:4])}"
        )
        if info['flags']:
            lines.append(f"  ⚡ {', '.join(info['flags'])}")
        lines.append("")
        
        # Save to scan history
        history.append({
            "mint": mint,
            "symbol": info["symbol"],
            "price_usd": info["price"],
            "market_cap": info["mc"],
            "liquidity_usd": info["liq"],
            "risk_score": info["risk"],
            "verdict": info["verdict"],
            "buyers": len(unique),
            "buyer_labels": unique,
            "scanned_at": datetime.now().isoformat(),
            "flags": info["flags"],
        })
    
    # Save history
    os.makedirs(os.path.dirname(SCAN_FILE), exist_ok=True)
    with open(SCAN_FILE, "w") as f:
        json.dump(history[-200:], f, indent=2)
    
    # Output for Hermes to deliver
    print("\n".join(lines))

if __name__ == "__main__":
    main()
