"""
Trade Manager - Handles position tracking, risk management, and trailing take-profit.
"""
import json, os, time
from datetime import datetime

TRADES_FILE = "/home/ubuntu/solana-memecoin-bot/data/trades.json"
BALANCE_FILE = "/home/ubuntu/solana-memecoin-bot/data/balance.json"

def load_trades():
    try:
        with open(TRADES_FILE) as f:
            return json.load(f)
    except:
        return {"open": [], "closed": [], "history": []}

def save_trades(data):
    os.makedirs(os.path.dirname(TRADES_FILE), exist_ok=True)
    with open(TRADES_FILE, "w") as f:
        json.dump(data, f, indent=2)

def load_balance():
    try:
        with open(BALANCE_FILE) as f:
            return json.load(f)
    except:
        return {"sol": 0.0, "usd": 0.0, "last_updated": 0}

def save_balance(bal):
    os.makedirs(os.path.dirname(BALANCE_FILE), exist_ok=True)
    with open(BALANCE_FILE, "w") as f:
        json.dump(bal, f, indent=2)

def calculate_position_size(sol_balance, conviction):
    """
    Calculate position size based on balance and conviction (0-100).
    Low conviction (0-33): 10% of balance
    Medium conviction (34-66): 15% of balance
    High conviction (67-100): 20% of balance
    """
    if conviction <= 33:
        pct = 0.10
    elif conviction <= 66:
        pct = 0.15
    else:
        pct = 0.20
    
    position = sol_balance * pct
    return round(position, 4)

def check_stop_loss(entry_price, current_price):
    """Returns True if position should be stopped out (40% loss)."""
    if entry_price <= 0:
        return False
    pnl_pct = ((current_price - entry_price) / entry_price) * 100
    return pnl_pct <= -40

def check_trailing_tp(position, current_price, market_cap=0):
    """
    Trailing take-profit logic with MC-based rules (Arif's strategy):
    
    If MC > $20K:
      - Low conviction (<50): TP at +50%, sell 50% of position
      - High conviction (>=50): follow standard +100% ladder
    
    If MC <= $20K (low cap gem):
      - Always follow standard +100% ladder
      - At +100%: sell 50% (recover initial)
      - At +100% from last TP: sell 50% of remaining
      - Continue halving on each +100% milestone
    
    Returns: (should_sell: bool, sell_pct: float, reason: str)
    """
    entry = position.get("entry_price", 0)
    if entry <= 0:
        return (False, 0, "")
    
    gain_pct = ((current_price - entry) / entry) * 100
    last_tp_price = position.get("last_tp_price", entry)
    tp_count = position.get("tp_count", 0)
    remaining_pct = position.get("remaining_pct", 100)
    conviction = position.get("conviction", 50)
    
    # === MC > $20K + LOW CONVICTION: early exit at +50% ===
    if market_cap > 20000 and conviction < 50:
        if tp_count == 0 and gain_pct >= 50:
            return (True, 50.0, f"TP1 (low conv, MC>${market_cap/1000:.0f}K): +{gain_pct:.0f}% - taking half")
        if tp_count > 0 and last_tp_price > 0:
            gain_from_last = ((current_price - last_tp_price) / last_tp_price) * 100
            if gain_from_last >= 50:
                sell_pct = remaining_pct * 0.5
                return (True, sell_pct, f"TP{tp_count+1} (low conv): +{gain_from_last:.0f}% from last - taking half")
        return (False, 0, "")
    
    # === STANDARD LADDER (+100% milestones) ===
    # Covers: MC <= $20K (any conviction) OR MC > $20K with high conviction
    
    # First TP: at +100% from entry — recover initial investment
    if tp_count == 0 and gain_pct >= 100:
        return (True, 50.0, f"TP1: +{gain_pct:.0f}% — recovering initial investment")
    
    # Subsequent TPs: at +100% from last TP price — take half of remaining
    if tp_count > 0 and last_tp_price > 0:
        gain_from_last = ((current_price - last_tp_price) / last_tp_price) * 100
        if gain_from_last >= 100:
            sell_pct = remaining_pct * 0.5
            return (True, sell_pct, f"TP{tp_count+1}: +{gain_from_last:.0f}% from last TP — taking half")
    
    return (False, 0, "")

def open_position(mint, symbol, entry_price, sol_amount, conviction, token_data=None):
    """Record a new position."""
    trades = load_trades()
    
    position = {
        "id": f"{mint[:8]}_{int(time.time())}",
        "mint": mint,
        "symbol": symbol,
        "entry_price": entry_price,
        "sol_amount": sol_amount,
        "token_amount": 0,  # filled after swap
        "conviction": conviction,
        "opened_at": datetime.now().isoformat(),
        "status": "open",
        "last_tp_price": entry_price,
        "tp_count": 0,
        "remaining_pct": 100,
        "total_sol_taken": 0,
        "token_data": token_data or {},
        "price_history": [{"price": entry_price, "time": time.time()}],
    }
    
    trades["open"].append(position)
    save_trades(trades)
    return position

def close_position(position_id, reason, exit_price, sol_received=0):
    """Close a position and record to history."""
    trades = load_trades()
    
    pos = None
    for i, p in enumerate(trades["open"]):
        if p["id"] == position_id:
            pos = trades["open"].pop(i)
            break
    
    if not pos:
        return None
    
    entry = pos["entry_price"]
    pnl_pct = ((exit_price - entry) / entry * 100) if entry > 0 else 0
    total_taken = pos.get("total_sol_taken", 0) + sol_received
    pnl_sol = total_taken - pos["sol_amount"]
    
    pos["status"] = "closed"
    pos["closed_at"] = datetime.now().isoformat()
    pos["exit_price"] = exit_price
    pos["reason"] = reason
    pos["pnl_pct"] = round(pnl_pct, 2)
    pos["pnl_sol"] = round(pnl_sol, 4)
    pos["total_sol_taken"] = round(total_taken, 4)
    
    trades["closed"].append(pos)
    trades["history"].append({
        "mint": pos["mint"],
        "symbol": pos["symbol"],
        "pnl_pct": pos["pnl_pct"],
        "pnl_sol": pos["pnl_sol"],
        "reason": reason,
        "time": datetime.now().isoformat(),
    })
    
    save_trades(trades)
    return pos

def get_portfolio_summary():
    """Get current portfolio summary for dashboard."""
    trades = load_trades()
    balance = load_balance()
    
    open_positions = trades.get("open", [])
    closed = trades.get("closed", [])
    history = trades.get("history", [])
    
    total_invested = sum(p.get("sol_amount", 0) for p in open_positions)
    total_taken = sum(p.get("total_sol_taken", 0) for p in open_positions)
    
    # Win/loss stats
    wins = [h for h in history if h.get("pnl_pct", 0) > 0]
    losses = [h for h in history if h.get("pnl_pct", 0) <= 0]
    total_pnl = sum(h.get("pnl_sol", 0) for h in history)
    
    win_rate = (len(wins) / len(history) * 100) if history else 0
    avg_win = (sum(h["pnl_pct"] for h in wins) / len(wins)) if wins else 0
    avg_loss = (sum(h["pnl_pct"] for h in losses) / len(losses)) if losses else 0
    
    return {
        "balance_sol": balance.get("sol", 0),
        "balance_usd": balance.get("usd", 0),
        "open_positions": len(open_positions),
        "open_positions_data": open_positions,
        "total_invested_sol": round(total_invested, 4),
        "total_taken_sol": round(total_taken, 4),
        "total_trades": len(history),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(win_rate, 1),
        "avg_win_pct": round(avg_win, 1),
        "avg_loss_pct": round(avg_loss, 1),
        "total_pnl_sol": round(total_pnl, 4),
        "recent_trades": history[-10:][::-1],
    }
