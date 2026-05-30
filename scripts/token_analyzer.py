"""
Solana Memecoin Token Analyzer v2
Uses: Helius RPC (on-chain) + DexScreener (price/liquidity/mcap)
"""

import requests
import json
import time
import sys
from dataclasses import dataclass, field
from typing import Optional

RPC = os.getenv("HELIUS_RPC_URL", "https://mainnet.helius-rpc.com?api-key=YOUR_KEY")
DEXSCREENER = "https://api.dexscreener.com"

# === On-chain RPC helpers ===

def rpc(method, params=None, timeout=20):
    payload = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params: payload["params"] = params
    try:
        r = requests.post(RPC, json=payload, timeout=timeout)
        return r.json()
    except requests.Timeout:
        return {"error": "RPC timeout"}
    except Exception as e:
        return {"error": str(e)}


def get_mint_info(mint: str) -> dict:
    """Get mint account: supply, decimals, mint_authority, freeze_authority."""
    result = rpc("getAccountInfo", [mint, {"encoding": "jsonParsed"}])
    if "result" in result and result.get("result", {}).get("value"):
        parsed = result["result"]["value"]["data"]["parsed"]["info"]
        return {
            "supply": int(parsed.get("supply", 0)),
            "decimals": int(parsed.get("decimals", 9)),
            "mintAuthority": parsed.get("mintAuthority"),
            "freezeAuthority": parsed.get("freezeAuthority"),
        }
    return None


def get_token_metadata(mint: str) -> dict:
    """Get metadata via Helius DAS getAsset."""
    payload = {"jsonrpc": "2.0", "id": 1, "method": "getAsset", "params": {"id": mint}}
    try:
        r = requests.post(RPC, json=payload, timeout=15)
        data = r.json()
        if "result" in data and data["result"]:
            result = data["result"]
            meta = result.get("content", {}).get("metadata", {})
            return {
                "name": meta.get("name", "Unknown"),
                "symbol": meta.get("symbol", "???"),
                "description": meta.get("description", ""),
                "image": meta.get("image", ""),
                "created": result.get("created_at", ""),
            }
    except:
        pass
    return {"name": "Unknown", "symbol": "???", "description": "", "image": ""}


def get_top_holders(mint: str, supply: int = 0) -> tuple:
    """Get top holders and calculate concentration. Returns (count, top10_pct, holders_list)."""
    result = rpc("getTokenLargestAccounts", [mint], timeout=20)
    if "error" in result or "result" not in result:
        return (0, 0.0, [])
    
    accounts = result["result"]["value"]
    holders = []
    for acc in accounts:
        amt = float(acc.get("uiAmountString", 0) or 0)
        pct = (amt / supply * 100) if supply > 0 else 0
        holders.append({"address": acc["address"], "amount": amt, "pct": pct})
    
    count = len(holders)
    top10_pct = sum(h["pct"] for h in holders[:10])
    return (count, top10_pct, holders[:10])


# === DexScreener API helpers ===

def get_dexscreener_data(mint: str) -> dict:
    """Get price, liquidity, market cap, volume from DexScreener."""
    try:
        r = requests.get(f"{DEXSCREENER}/latest/dex/tokens/{mint}", timeout=10)
        if r.status_code != 200:
            return {}
        data = r.json()
        pairs = data.get("pairs", [])
        if not pairs:
            return {"no_pool": True}
        
        # Pick the pair with highest liquidity
        best = max(pairs, key=lambda p: p.get("liquidity", {}).get("usd", 0))
        liq = best.get("liquidity", {})
        
        return {
            "price_usd": float(best.get("priceUsd", 0) or 0),
            "price_native": float(best.get("priceNative", 0) or 0),
            "liquidity_usd": float(liq.get("usd", 0) or 0),
            "fdv": float(best.get("fdv", 0) or 0),
            "market_cap": float(best.get("marketCap", 0) or 0),
            "volume_24h": float(best.get("volume", {}).get("h24", 0) or 0),
            "price_change_5m": float(best.get("priceChange", {}).get("m5", 0) or 0),
            "price_change_1h": float(best.get("priceChange", {}).get("h1", 0) or 0),
            "price_change_24h": float(best.get("priceChange", {}).get("h24", 0) or 0),
            "pair_created": best.get("pairCreatedAt", 0),
            "dex": best.get("dexId", ""),
            "pair_address": best.get("pairAddress", ""),
            "base_token": best.get("baseToken", {}).get("symbol", ""),
            "txns_5m_buys": best.get("txns", {}).get("m5", {}).get("buys", 0),
            "txns_5m_sells": best.get("txns", {}).get("m5", {}).get("sells", 0),
            "txns_1h_buys": best.get("txns", {}).get("h1", {}).get("buys", 0),
            "txns_1h_sells": best.get("txns", {}).get("h1", {}).get("sells", 0),
            "website": best.get("info", {}).get("websites", []),
            "socials": best.get("info", {}).get("socials", []),
        }
    except Exception as e:
        return {"error": str(e)}


# === Analysis Engine ===

@dataclass
class TokenReport:
    mint: str
    name: str = "Unknown"
    symbol: str = "???"
    price_usd: float = 0.0
    market_cap: float = 0.0
    liquidity_usd: float = 0.0
    fdv: float = 0.0
    volume_24h: float = 0.0
    holder_count: int = 0
    top10_pct: float = 0.0
    has_mint_authority: bool = False
    has_freeze_authority: bool = False
    price_change_5m: float = 0.0
    price_change_1h: float = 0.0
    buy_sell_ratio_1h: float = 0.0
    risk_score: int = 0  # 0 = safest, 100 = extreme risk
    flags: list = field(default_factory=list)
    verdict: str = "SKIP"
    top_holders: list = field(default_factory=list)
    dex_data: dict = field(default_factory=dict)
    pair_age_hours: float = 0.0


def analyze(mint: str) -> TokenReport:
    """Run full analysis on a token mint address."""
    report = TokenReport(mint=mint)
    risk = 0
    
    # --- On-chain data ---
    mint_info = get_mint_info(mint)
    if not mint_info:
        report.flags.append("❌ Token not found on-chain")
        report.risk_score = 100
        report.verdict = "SKIP"
        return report
    
    meta = get_token_metadata(mint)
    report.name = meta["name"]
    report.symbol = meta["symbol"]
    
    # Authority checks
    report.has_mint_authority = mint_info["mintAuthority"] is not None
    report.has_freeze_authority = mint_info["freezeAuthority"] is not None
    
    if report.has_mint_authority:
        report.flags.append("🚨 MINT AUTHORITY ACTIVE — dev can print more tokens")
        risk += 25
    if report.has_freeze_authority:
        report.flags.append("🚨 FREEZE AUTHORITY ACTIVE — dev can freeze your wallet")
        risk += 15
    
    # Holder analysis
    supply_ui = mint_info["supply"] / (10 ** mint_info["decimals"])
    holder_count, top10_pct, top_holders = get_top_holders(mint, mint_info["supply"])
    report.holder_count = holder_count
    report.top10_pct = top10_pct
    report.top_holders = top_holders
    
    if top10_pct > 80:
        report.flags.append(f"🚨 TOP10 hold {top10_pct:.1f}% — extreme whale concentration")
        risk += 25
    elif top10_pct > 60:
        report.flags.append(f"⚠️ TOP10 hold {top10_pct:.1f}% — high concentration")
        risk += 15
    elif top10_pct > 40:
        report.flags.append(f"⚡ TOP10 hold {top10_pct:.1f}%")
        risk += 5
    
    if holder_count < 10:
        report.flags.append(f"⚠️ Only {holder_count} known holders")
        risk += 10
    
    # --- DexScreener data ---
    dex = get_dexscreener_data(mint)
    report.dex_data = dex
    
    if dex.get("no_pool"):
        report.flags.append("❌ No DEX pool found — not tradeable")
        risk += 40
    elif dex.get("error"):
        report.flags.append(f"⚠️ DexScreener error: {dex['error']}")
        risk += 5
    else:
        report.price_usd = dex.get("price_usd", 0)
        report.market_cap = dex.get("market_cap", 0)
        report.liquidity_usd = dex.get("liquidity_usd", 0)
        report.fdv = dex.get("fdv", 0)
        report.volume_24h = dex.get("volume_24h", 0)
        report.price_change_5m = dex.get("price_change_5m", 0)
        report.price_change_1h = dex.get("price_change_1h", 0)
        
        # Pair age
        created = dex.get("pair_created", 0)
        if created > 0:
            age_hours = (time.time() * 1000 - created) / 3600000
            report.pair_age_hours = age_hours
            if age_hours < 0.08:  # < 5 min
                report.flags.append("⚡ VERY NEW (< 5 min) — extreme volatility")
                risk += 15
            elif age_hours < 1:
                report.flags.append("⚡ New token (< 1 hour)")
                risk += 5
        
        # Liquidity check
        liq = report.liquidity_usd
        if liq < 1000:
            report.flags.append(f"🚨 EXTREMELY LOW LIQUIDITY: ${liq:,.0f}")
            risk += 30
        elif liq < 5000:
            report.flags.append(f"⚠️ Low liquidity: ${liq:,.0f}")
            risk += 15
        elif liq < 20000:
            report.flags.append(f"⚡ Moderate liquidity: ${liq:,.0f}")
            risk += 5
        
        # Buy/sell ratio (momentum)
        buys = dex.get("txns_1h_buys", 0)
        sells = dex.get("txns_1h_sells", 0)
        if sells > 0:
            ratio = buys / sells
            report.buy_sell_ratio_1h = ratio
            if ratio < 0.5:
                report.flags.append(f"📉 Heavy selling: {buys}B / {sells}S (1h)")
                risk += 10
            elif ratio > 2.0:
                report.flags.append(f"📈 Strong buying: {buys}B / {sells}S (1h)")
        
        # Price dump check
        if report.price_change_1h < -30:
            report.flags.append(f"📉 DUMPING: {report.price_change_1h:.1f}% in 1h")
            risk += 15
        elif report.price_change_1h < -10:
            report.flags.append(f"📉 Down {report.price_change_1h:.1f}% in 1h")
            risk += 5
    
    # Cap risk score
    report.risk_score = min(risk, 100)
    
    # Verdict
    if report.risk_score >= 60:
        report.verdict = "🚫 SKIP — Too risky"
    elif report.risk_score >= 40:
        report.verdict = "⚠️ CAUTION — Tiny position only"
    elif report.risk_score >= 25:
        report.verdict = "⚡ MODERATE — Worth considering"
    else:
        report.verdict = "✅ LOOKS GOOD — Low risk profile"
    
    return report


def format_report(r: TokenReport) -> str:
    bar = "🟥" * (r.risk_score // 20 + (1 if r.risk_score % 20 > 0 else 0))
    bar = bar[:5].ljust(5, "⬜")
    
    sol_mc = f"${r.market_cap/1e6:.2f}M" if r.market_cap >= 1e6 else f"${r.market_cap/1e3:.1f}K" if r.market_cap >= 1e3 else f"${r.market_cap:.0f}"
    sol_liq = f"${r.liquidity_usd/1e6:.2f}M" if r.liquidity_usd >= 1e6 else f"${r.liquidity_usd/1e3:.1f}K" if r.liquidity_usd >= 1e3 else f"${r.liquidity_usd:.0f}"
    sol_vol = f"${r.volume_24h/1e6:.2f}M" if r.volume_24h >= 1e6 else f"${r.volume_24h/1e3:.1f}K" if r.volume_24h >= 1e3 else f"${r.volume_24h:.0f}"
    
    age_str = f"{r.pair_age_hours:.1f}h" if r.pair_age_hours >= 1 else f"{r.pair_age_hours*60:.0f}m"
    
    lines = [
        "",
        f"{'━'*45}",
        f"🔍 {r.symbol} — {r.name}",
        f"{'━'*45}",
        f"📋 Mint: {r.mint}",
        f"💰 Price: ${r.price_usd:.8f}" if r.price_usd < 0.01 else f"💰 Price: ${r.price_usd:.6f}",
        f"📊 MC: {sol_mc}  |  Liq: {sol_liq}",
        f"📈 Vol 24h: {sol_vol}",
        f"⏰ Age: {age_str}",
        f"",
        f"👥 Holders: {r.holder_count}  |  Top10: {r.top10_pct:.1f}%",
        f"🔐 Mint Auth: {'❌ YES' if r.has_mint_authority else '✅ No'}",
        f"🧊 Freeze Auth: {'❌ YES' if r.has_freeze_authority else '✅ No'}",
        f"",
        f"📉 5m: {r.price_change_5m:+.1f}%  |  1h: {r.price_change_1h:+.1f}%",
        f"🔄 Buy/Sell 1h: {r.buy_sell_ratio_1h:.2f}",
        f"",
        f"🎯 RISK: {r.risk_score}/100 [{bar}]",
        f"📊 VERDICT: {r.verdict}",
    ]
    
    if r.flags:
        lines.append("")
        lines.append("Flags:")
        for f in r.flags:
            lines.append(f"  {f}")
    
    if r.top_holders:
        lines.append("")
        lines.append("Top 5 Holders:")
        for i, h in enumerate(r.top_holders[:5], 1):
            lines.append(f"  {i}. {h['address'][:8]}...{h['address'][-4:]} — {h['pct']:.2f}%")
    
    lines.append(f"{'━'*45}")
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 token_analyzer.py <TOKEN_MINT>")
        print("\nExample memecoins to test:")
        print("  WIF: EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm")
        print("  BONK: DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263")
        sys.exit(1)
    
    mint = sys.argv[1]
    print(f"⏳ Analyzing {mint}...")
    result = analyze(mint)
    print(format_report(result))
