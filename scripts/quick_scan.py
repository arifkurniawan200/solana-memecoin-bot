import os
#!/usr/bin/env python3
"""
Quick Scan v2 - Scan wallets, analyze tokens, save to dashboard history.
Usage: python3 quick_scan.py [--top N] [--wallets N]
"""
import json, sys, os, time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import requests
from token_analyzer import analyze, format_report

HELIUS_API = "https://api.helius.xyz"
API_KEY = os.getenv("HELIUS_API_KEY", "YOUR_KEY")
CONFIG = os.getenv("WALLETS_PATH", str(os.path.dirname(__file__).strip("/scripts") + "/config/wallets.json"))
SCAN_FILE = os.getenv("SCAN_HISTORY", str(os.path.dirname(__file__).strip("/scripts") + "/data/scan_history.json"))
SOL_MINT = "So11111111111111111111111111111111111111112"

def load_wallets():
    with open(CONFIG) as f:
        wallets = json.load(f)
    return [w for w in wallets if w.get("alerts_on", True)]

def load_scan_history():
    try:
        with open(SCAN_FILE) as f:
            return json.load(f)
    except:
        return []

def save_scan_history(scans):
    os.makedirs(os.path.dirname(SCAN_FILE), exist_ok=True)
    # Keep last 200 scans
    with open(SCAN_FILE, "w") as f:
        json.dump(scans[-200:], f, indent=2)

def get_wallet_txns(address, limit=5):
    try:
        url = f"{HELIUS_API}/v0/addresses/{address}/transactions?api-key={API_KEY}&limit={limit}"
        r = requests.get(url, timeout=15)
        return r.json() if r.status_code == 200 else []
    except:
        return []

def find_recent_buys(wallets, max_wallets=20):
    """Scan wallets for recent BUY activity."""
    buys = {}
    for w in wallets[:max_wallets]:
        addr = w["address"]
        label = w["label"]
        txns = get_wallet_txns(addr, 3)
        
        for tx in txns:
            if tx.get("err") is not None:
                continue
            for t in tx.get("tokenTransfers", []):
                mint = t.get("mint", "")
                if mint == SOL_MINT or not mint:
                    continue
                if t.get("toUserAccount") == addr and t.get("tokenAmount", 0) > 0:
                    if mint not in buys:
                        buys[mint] = []
                    buys[mint].append({
                        "wallet": addr,
                        "label": label,
                        "amount": t.get("tokenAmount", 0),
                    })
        time.sleep(0.2)
    return buys

def run_scan(top_n=5, max_wallets=20):
    print(f"{'━'*50}")
    print(f"📡 SOLANA MEMECOIN QUICK SCAN")
    print(f"   {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'━'*50}")
    
    wallets = load_wallets()
    print(f"\n🔍 Scanning {min(max_wallets, len(wallets))}/{len(wallets)} wallets...")
    
    buys = find_recent_buys(wallets, max_wallets)
    
    if not buys:
        print("\n😴 No recent BUY activity detected.")
        return []
    
    sorted_tokens = sorted(buys.items(), key=lambda x: len(x[1]), reverse=True)
    print(f"\n📊 Found {len(sorted_tokens)} tokens being bought")
    
    history = load_scan_history()
    results = []
    
    for i, (mint, buyers) in enumerate(sorted_tokens[:top_n]):
        unique_wallets = len(set(b["wallet"] for b in buyers))
        wallet_labels = list(set(b["label"] for b in buyers))
        
        print(f"\n{'━'*50}")
        print(f"🎯 #{i+1}: {mint}")
        print(f"   Bought by {unique_wallets} wallets: {', '.join(wallet_labels[:5])}")
        print(f"{'━'*50}")
        
        try:
            report = analyze(mint)
            print(format_report(report))
            
            # Save to history
            scan_entry = {
                "mint": mint,
                "symbol": report.symbol,
                "name": report.name,
                "price_usd": report.price_usd,
                "market_cap": report.market_cap,
                "liquidity_usd": report.liquidity_usd,
                "risk_score": report.risk_score,
                "verdict": report.verdict,
                "holders": report.holder_count,
                "top10_pct": report.top10_pct,
                "has_mint_authority": report.has_mint_authority,
                "has_freeze_authority": report.has_freeze_authority,
                "price_change_5m": report.price_change_5m,
                "price_change_1h": report.price_change_1h,
                "buyers": unique_wallets,
                "buyer_labels": wallet_labels,
                "scanned_at": datetime.now().isoformat(),
                "flags": report.flags,
            }
            results.append(scan_entry)
            history.append(scan_entry)
        except Exception as e:
            print(f"   ⚠️ Analysis error: {e}")
        
        time.sleep(1)
    
    save_scan_history(history)
    
    print(f"\n{'━'*50}")
    print(f"✅ Scan complete. {len(results)} tokens analyzed & saved.")
    print(f"{'━'*50}")
    return results


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--top", type=int, default=5)
    parser.add_argument("--wallets", type=int, default=20)
    args = parser.parse_args()
    run_scan(args.top, args.wallets)
