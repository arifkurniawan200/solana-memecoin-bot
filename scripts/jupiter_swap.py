import os
#!/usr/bin/env python3
"""
Jupiter Swap - Execute swaps via Jupiter Aggregator v6.
Usage: 
  python3 jupiter_swap.py quote <mint> <sol_amount>
  python3 jupiter_swap.py buy <mint> <sol_amount> [--slippage 50]
  python3 jupiter_swap.py sell <mint> <pct> [--slippage 50]
  python3 jupiter_swap.py balance
"""
import json, os, sys, time, base64, requests
from solders.keypair import Keypair
from solders.transaction import VersionedTransaction

HELIUS_RPC = os.getenv("HELIUS_RPC_URL", "https://mainnet.helius-rpc.com?api-key=YOUR_KEY")
JUPITER_API = "https://api.jup.ag/swap/v1"
SOL_MINT = "So11111111111111111111111111111111111111112"
WALLET_PATH = os.getenv("WALLET_CONFIG_PATH", os.path.join(os.path.dirname(__file__), "..", "config", "trading_wallet.json"))
SLIPPAGE_BPS = 500  # 5% default slippage


def load_wallet():
    with open(WALLET_PATH) as f:
        data = json.load(f)
    return Keypair.from_bytes(bytes(data["secret_key"]))


def get_sol_balance(pubkey):
    """Get SOL balance in lamports."""
    r = requests.post(HELIUS_RPC, json={
        "jsonrpc": "2.0", "id": 1,
        "method": "getBalance",
        "params": [str(pubkey)]
    }, timeout=10)
    return r.json().get("result", {}).get("value", 0)


def get_token_balance(mint, pubkey):
    """Get token balance (raw amount)."""
    r = requests.post(HELIUS_RPC, json={
        "jsonrpc": "2.0", "id": 1,
        "method": "getTokenAccountsByOwner",
        "params": [
            str(pubkey),
            {"mint": mint},
            {"encoding": "jsonParsed"}
        ]
    }, timeout=10)
    accounts = r.json().get("result", {}).get("value", [])
    if not accounts:
        return 0, 0
    info = accounts[0]["account"]["data"]["parsed"]["info"]["tokenAmount"]
    return int(info["amount"]), info.get("uiAmount", 0)


def get_token_price(mint):
    """Get token price from DexScreener."""
    try:
        r = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{mint}", timeout=10)
        pairs = r.json().get("pairs", [])
        if pairs:
            return {
                "price": float(pairs[0].get("priceUsd", 0)),
                "mc": pairs[0].get("marketCap", 0) or pairs[0].get("fdv", 0),
                "liq": pairs[0].get("liquidity", {}).get("usd", 0),
                "symbol": pairs[0].get("baseToken", {}).get("symbol", "???"),
            }
    except:
        pass
    return None


def get_quote(input_mint, output_mint, amount, slippage_bps=SLIPPAGE_BPS):
    """Get Jupiter quote for swap."""
    params = {
        "inputMint": input_mint,
        "outputMint": output_mint,
        "amount": str(int(amount)),
        "slippageBps": slippage_bps,
        "swapMode": "ExactIn",
    }
    r = requests.get(f"{JUPITER_API}/quote", params=params, timeout=15)
    if r.status_code != 200:
        print(f"❌ Quote error: {r.status_code} - {r.text}")
        return None
    return r.json()


def execute_swap(quote, keypair):
    """Execute swap transaction via Jupiter."""
    # Get swap transaction
    r = requests.post(f"{JUPITER_API}/swap", json={
        "quoteResponse": quote,
        "userPublicKey": str(keypair.pubkey()),
        "wrapAndUnwrapSol": True,
        "dynamicComputeUnitLimit": True,
        "prioritizationFeeLamports": "auto",
    }, timeout=30)
    
    if r.status_code != 200:
        print(f"❌ Swap API error: {r.status_code} - {r.text}")
        return None
    
    swap_data = r.json()
    swap_tx = base64.b64decode(swap_data["swapTransaction"])
    
    # Deserialize, sign, and send
    tx = VersionedTransaction.from_bytes(swap_tx)
    
    # Sign the transaction
    signed_tx = VersionedTransaction(tx.message, [keypair])
    
    # Send
    raw = bytes(signed_tx)
    encoded = base64.b64encode(raw).decode()
    
    r = requests.post(HELIUS_RPC, json={
        "jsonrpc": "2.0", "id": 1,
        "method": "sendTransaction",
        "params": [encoded, {
            "encoding": "base64",
            "skipPreflight": True,
            "preflightCommitment": "confirmed",
            "maxRetries": 3,
        }]
    }, timeout=30)
    
    result = r.json()
    if "result" in result:
        return result["result"]
    else:
        print(f"❌ Send error: {result.get('error', result)}")
        return None


def confirm_transaction(sig, max_wait=30):
    """Wait for transaction confirmation."""
    for i in range(max_wait // 2):
        time.sleep(2)
        r = requests.post(HELIUS_RPC, json={
            "jsonrpc": "2.0", "id": 1,
            "method": "getSignatureStatuses",
            "params": [[sig], {"searchTransactionHistory": True}]
        }, timeout=10)
        statuses = r.json().get("result", {}).get("value", [])
        if statuses and statuses[0]:
            status = statuses[0]
            if status.get("confirmationStatus") in ("confirmed", "finalized"):
                if status.get("err"):
                    return {"confirmed": True, "error": status["err"]}
                return {"confirmed": True, "error": None}
    return {"confirmed": False, "error": "timeout"}


def buy(mint, sol_amount, slippage_bps=SLIPPAGE_BPS):
    """Buy token with SOL."""
    keypair = load_wallet()
    pubkey = keypair.pubkey()
    
    lamports = int(sol_amount * 1e9)
    
    # Check balance
    balance = get_sol_balance(pubkey)
    if balance < lamports:
        print(f"❌ Insufficient balance: {balance/1e9:.4f} SOL < {sol_amount} SOL")
        return None
    
    # Get token info
    token_info = get_token_price(mint)
    symbol = token_info["symbol"] if token_info else "???"
    
    print(f"🔄 Buying {symbol} with {sol_amount} SOL...")
    print(f"   Slippage: {slippage_bps/100}%")
    
    # Get quote
    quote = get_quote(SOL_MINT, mint, lamports, slippage_bps)
    if not quote:
        return None
    
    out_amount = int(quote.get("outAmount", 0))
    price_impact = float(quote.get("priceImpactPct", 0))
    print(f"   Expected: {out_amount} {symbol}")
    print(f"   Price impact: {price_impact:.2f}%")
    
    if price_impact > 10:
        print(f"⚠️  High price impact ({price_impact:.2f}%)! Aborting.")
        return None
    
    # Execute
    sig = execute_swap(quote, keypair)
    if not sig:
        return None
    
    print(f"📤 TX sent: {sig}")
    print(f"   Confirming...")
    
    # Confirm
    result = confirm_transaction(sig)
    if result["confirmed"] and not result["error"]:
        entry_price = token_info["price"] if token_info else 0
        print(f"✅ BUY confirmed!")
        print(f"   Token: {symbol}")
        print(f"   Spent: {sol_amount} SOL")
        print(f"   Got: ~{out_amount} {symbol}")
        print(f"   Entry price: ${entry_price}")
        print(f"   TX: https://solscan.io/tx/{sig}")
        return {
            "success": True,
            "tx": sig,
            "mint": mint,
            "symbol": symbol,
            "sol_spent": sol_amount,
            "tokens_received": out_amount,
            "entry_price": entry_price,
            "mc": token_info.get("mc", 0) if token_info else 0,
            "liq": token_info.get("liq", 0) if token_info else 0,
        }
    else:
        print(f"❌ TX failed: {result['error']}")
        return None


def sell(mint, sell_pct=100, slippage_bps=SLIPPAGE_BPS):
    """Sell token for SOL."""
    keypair = load_wallet()
    pubkey = keypair.pubkey()
    
    # Get token balance
    raw_amount, ui_amount = get_token_balance(mint, pubkey)
    if raw_amount <= 0:
        print(f"❌ No tokens to sell for {mint[:12]}...")
        return None
    
    sell_amount = int(raw_amount * sell_pct / 100)
    print(f"🔄 Selling {sell_pct}% ({ui_amount * sell_pct / 100:.4f} tokens)...")
    
    token_info = get_token_price(mint)
    symbol = token_info["symbol"] if token_info else "???"
    
    # Get quote
    quote = get_quote(mint, SOL_MINT, sell_amount, slippage_bps)
    if not quote:
        return None
    
    out_sol = int(quote.get("outAmount", 0)) / 1e9
    print(f"   Expected: {out_sol:.6f} SOL")
    
    # Execute
    sig = execute_swap(quote, keypair)
    if not sig:
        return None
    
    print(f"📤 TX sent: {sig}")
    result = confirm_transaction(sig)
    if result["confirmed"] and not result["error"]:
        print(f"✅ SELL confirmed!")
        print(f"   Got: ~{out_sol:.6f} SOL")
        print(f"   TX: https://solscan.io/tx/{sig}")
        return {
            "success": True,
            "tx": sig,
            "mint": mint,
            "symbol": symbol,
            "tokens_sold": sell_amount,
            "sol_received": out_sol,
        }
    else:
        print(f"❌ TX failed: {result['error']}")
        return None


def show_balance():
    """Show wallet balance."""
    keypair = load_wallet()
    pubkey = keypair.pubkey()
    
    sol_lamports = get_sol_balance(pubkey)
    sol = sol_lamports / 1e9
    
    # Get SOL price
    try:
        r = requests.get("https://api.coingecko.com/api/v3/simple/price?ids=solana&vs_currencies=usd", timeout=10)
        sol_price = r.json()["solana"]["usd"]
    except:
        sol_price = 0
    
    print(f"{'━'*40}")
    print(f"💳 Wallet: {pubkey}")
    print(f"{'━'*40}")
    print(f"☀️  SOL: {sol:.6f} (${sol * sol_price:.2f})")
    
    # Check for any token accounts
    r = requests.post(HELIUS_RPC, json={
        "jsonrpc": "2.0", "id": 1,
        "method": "getTokenAccountsByOwner",
        "params": [
            str(pubkey),
            {"programId": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"},
            {"encoding": "jsonParsed"}
        ]
    }, timeout=10)
    
    accounts = r.json().get("result", {}).get("value", [])
    if accounts:
        print(f"\n📦 Token Holdings:")
        for acc in accounts:
            info = acc["account"]["data"]["parsed"]["info"]
            amt = info["tokenAmount"]
            if float(amt.get("uiAmount", 0)) > 0:
                print(f"   {info['mint'][:20]}... = {amt['uiAmount']}")
    
    print(f"{'━'*40}")
    return {"sol": sol, "sol_usd": sol * sol_price}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    
    cmd = sys.argv[1]
    
    if cmd == "balance":
        show_balance()
    elif cmd == "quote":
        if len(sys.argv) < 4:
            print("Usage: jupiter_swap.py quote <mint> <sol_amount>")
            sys.exit(1)
        mint = sys.argv[2]
        amount = int(float(sys.argv[3]) * 1e9)
        quote = get_quote(SOL_MINT, mint, amount)
        if quote:
            print(json.dumps(quote, indent=2))
    elif cmd == "buy":
        if len(sys.argv) < 4:
            print("Usage: jupiter_swap.py buy <mint> <sol_amount> [--slippage 50]")
            sys.exit(1)
        mint = sys.argv[2]
        sol = float(sys.argv[3])
        slippage = SLIPPAGE_BPS
        if "--slippage" in sys.argv:
            idx = sys.argv.index("--slippage")
            slippage = int(float(sys.argv[idx+1]) * 100)
        buy(mint, sol, slippage)
    elif cmd == "sell":
        if len(sys.argv) < 3:
            print("Usage: jupiter_swap.py sell <mint> [pct] [--slippage 50]")
            sys.exit(1)
        mint = sys.argv[2]
        pct = float(sys.argv[3]) if len(sys.argv) > 3 and not sys.argv[3].startswith("--") else 100
        slippage = SLIPPAGE_BPS
        if "--slippage" in sys.argv:
            idx = sys.argv.index("--slippage")
            slippage = int(float(sys.argv[idx+1]) * 100)
        sell(mint, pct, slippage)
    else:
        print(f"Unknown command: {cmd}")
        print(__doc__)
