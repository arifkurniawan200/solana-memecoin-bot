import os
"""
Wallet Monitor - Track buy/sell activity of watched wallets on Solana.
Uses Helius Enhanced Transactions API.
"""

import requests
import json
import time
import sys
from datetime import datetime

RPC = os.getenv("HELIUS_RPC_URL", "https://mainnet.helius-rpc.com?api-key=YOUR_KEY")
HELIUS_API = "https://api.helius.xyz"
API_KEY=os.get...Y", "YOUR_KEY")

# === Wallet tracking config ===
WATCHED_WALLETS = []
DATA_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "wallet_activity.json")
SOL_MINT = "So11111111111111111111111111111111111111112"
PUMP_FUN = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"


def load_wallets():
    """Load watched wallets from config file."""
    global WATCHED_WALLETS
    try:
        with open(os.path.join(os.path.dirname(__file__), "..", "config", "wallets.json"), "r") as f:
            WATCHED_WALLETS = json.load(f)
    except FileNotFoundError:
        WATCHED_WALLETS = []


def get_recent_transactions(wallet: str, limit: int = 10) -> list:
    """Get recent transactions for a wallet using Helius Enhanced API."""
    try:
        url = f"{HELIUS_API}/v0/addresses/{wallet}/transactions?api-key={API_KEY}&limit={limit}"
        r = requests.get(url, timeout=15)
        if r.status_code == 200:
            return r.json()
    except Exception as e:
        print(f"  Error fetching txns for {wallet[:8]}...: {e}")
    return []


def parse_swap_activity(txn: dict, wallet: str) -> dict:
    """Parse a transaction to find token swap/buy/sell activity."""
    result = {
        "signature": txn.get("signature", ""),
        "timestamp": txn.get("timestamp", 0),
        "type": txn.get("type", "UNKNOWN"),
        "description": txn.get("description", ""),
        "tokens_involved": [],
        "sol_amount": 0,
        "success": txn.get("err") is None,
    }
    
    # Parse token transfers
    transfers = txn.get("tokenTransfers", [])
    native = txn.get("nativeTransfers", [])
    
    sol_change = 0
    for n in native:
        if n.get("fromUserAccount") == wallet:
            sol_change -= n.get("amount", 0) / 1e9
        if n.get("toUserAccount") == wallet:
            sol_change += n.get("amount", 0) / 1e9
    
    result["sol_amount"] = round(sol_change, 4)
    
    for t in transfers:
        token = {
            "mint": t.get("mint", ""),
            "token_amount": t.get("tokenAmount", 0),
            "from": t.get("fromUserAccount", ""),
            "to": t.get("toUserAccount", ""),
        }
        # Determine if buying or selling
        if t.get("toUserAccount") == wallet:
            token["action"] = "BUY"
        elif t.get("fromUserAccount") == wallet:
            token["action"] = "SELL"
        else:
            token["action"] = "TRANSFER"
        
        # Skip SOL wrapped and empty
        if t.get("mint") != SOL_MINT and t.get("tokenAmount", 0) > 0:
            result["tokens_involved"].append(token)
    
    return result


def monitor_wallets():
    """Check all watched wallets for recent activity."""
    load_wallets()
    
    if not WATCHED_WALLETS:
        print("No wallets configured. Add wallets to config/wallets.json")
        return []
    
    all_activity = []
    
    for w in WATCHED_WALLETS:
        addr = w["address"]
        label = w.get("label", addr[:8])
        print(f"🔍 Checking {label} ({addr[:8]}...{addr[-4:]})...")
        
        txns = get_recent_transactions(addr, limit=5)
        if not txns:
            print(f"  No recent transactions")
            continue
        
        for txn in txns[:5]:
            activity = parse_swap_activity(txn, addr)
            if activity["tokens_involved"]:
                for token in activity["tokens_involved"]:
                    if token["action"] in ("BUY", "SELL"):
                        entry = {
                            "wallet": addr[:8] + "..." + addr[-4:],
                            "wallet_label": label,
                            "action": token["action"],
                            "mint": token["mint"],
                            "token_amount": token["token_amount"],
                            "sol_amount": activity["sol_amount"],
                            "signature": activity["signature"],
                            "timestamp": activity["timestamp"],
                            "description": activity["description"],
                        }
                        all_activity.append(entry)
                        
                        emoji = "🟢" if token["action"] == "BUY" else "🔴"
                        print(f"  {emoji} {token['action']}: {token['token_amount']:,.2f} tokens")
                        print(f"     Mint: {token['mint']}")
                        print(f"     SOL: {activity['sol_amount']:+.4f}")
                        print(f"     Sig: {activity['signature'][:20]}...")
        
        time.sleep(0.5)  # Rate limiting
    
    # Save activity
    if all_activity:
        try:
            existing = []
            try:
                with open(DATA_FILE, "r") as f:
                    existing = json.load(f)
            except:
                pass
            existing = (existing + all_activity)[-500:]  # Keep last 500
            with open(DATA_FILE, "w") as f:
                json.dump(existing, f, indent=2)
        except Exception as e:
            print(f"Warning: Could not save activity: {e}")
    
    return all_activity


def format_activity_summary(activities: list) -> str:
    """Format activity into a readable summary."""
    if not activities:
        return "No recent trading activity from watched wallets."
    
    lines = [
        "",
        f"{'━'*40}",
        f"📡 WALLET ACTIVITY REPORT",
        f"   {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"{'━'*40}",
    ]
    
    for a in activities:
        emoji = "🟢 BUY" if a["action"] == "BUY" else "🔴 SELL"
        lines.append(f"")
        lines.append(f"{emoji} by {a['wallet_label']}")
        lines.append(f"  Token: {a['mint'][:12]}...")
        lines.append(f"  Amount: {a['token_amount']:,.2f} tokens")
        lines.append(f"  SOL: {a['sol_amount']:+.4f}")
        lines.append(f"  Time: {datetime.fromtimestamp(a['timestamp']/1000).strftime('%H:%M:%S') if a['timestamp'] > 0 else 'N/A'}")
    
    lines.append(f"{'━'*40}")
    return "\n".join(lines)


if __name__ == "__main__":
    activities = monitor_wallets()
    print(format_activity_summary(activities))
