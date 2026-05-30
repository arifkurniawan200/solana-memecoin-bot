"""
Solana Memecoin Bot - Configuration
Reads from environment variables or .env file.
"""
import os
from pathlib import Path

# === RPC CONFIG ===
HELIUS_RPC = os.getenv("HELIUS_RPC_URL", "https://mainnet.helius-rpc.com?api-key=YOUR_KEY")
HELIUS_API_KEY = os.getenv("HELIUS_API_KEY", "YOUR_KEY")
HELIUS_API = "https://api.helius.xyz"

# === TRADING WALLET ===
WALLET_CONFIG_PATH = os.getenv("WALLET_CONFIG_PATH", str(Path(__file__).parent / "trading_wallet.json"))

# === RISK MANAGEMENT ===
MAX_POSITION_PCT = int(os.getenv("MAX_POSITION_PCT", "20"))
MIN_POSITION_PCT = int(os.getenv("MIN_POSITION_PCT", "10"))
DEFAULT_POSITION_PCT = int(os.getenv("DEFAULT_POSITION_PCT", "15"))
STOP_LOSS_PCT = int(os.getenv("STOP_LOSS_PCT", "40"))
MAX_CONCURRENT_POSITIONS = int(os.getenv("MAX_CONCURRENT_POSITIONS", "8"))
COOLDOWN_SECONDS = int(os.getenv("COOLDOWN_SECONDS", "120"))

# === TOKEN FILTERS ===
MIN_LIQUIDITY_USD = int(os.getenv("MIN_LIQUIDITY", "3000"))
MIN_HOLDERS = int(os.getenv("MIN_HOLDERS", "20"))
MAX_TOP10_CONCENTRATION = int(os.getenv("MAX_TOP10", "80"))
MAX_RISK_SCORE = int(os.getenv("MAX_RISK", "50"))
MIN_CONVICTION = int(os.getenv("MIN_CONVICTION", "35"))
MAX_PRICE_IMPACT = float(os.getenv("MAX_PRICE_IMPACT", "8"))

# === DEX ===
JUPITER_API = "https://api.jup.ag/swap/v1"
DEXSCREENER_API = "https://api.dexscreener.com"
SOL_MINT = "So11111111111111111111111111111111111111112"

# === TRADING SETTINGS ===
SLIPPAGE_BPS = int(os.getenv("SLIPPAGE_BPS", "700"))
DEFAULT_SLIPPAGE = 500

# === WALLET TRACKING ===
WALLETS_PATH = str(Path(__file__).parent / "wallets.json")

# === CONVICTION SCORING ===
CONVICTION_WEIGHTS = {
    "multiple_wallets_buying": 20,
    "high_buy_sell_ratio": 15,
    "liquidity_growing": 10,
    "no_mint_authority": 10,
    "no_freeze_authority": 5,
    "holder_growth": 10,
    "age_sweet_spot": 10,
    "whale_accumulation": 10,
    "social_presence": 5,
    "price_momentum": 5,
}

# === PATHS ===
LOG_FILE = str(Path(__file__).parent.parent / "logs" / "bot.log")
TRADES_FILE = str(Path(__file__).parent.parent / "data" / "trades.json")
SCAN_HISTORY = str(Path(__file__).parent.parent / "data" / "scan_history.json")
BALANCE_FILE = str(Path(__file__).parent.parent / "data" / "balance.json")

# === DASHBOARD ===
DASHBOARD_PORT = int(os.getenv("DASHBOARD_PORT", "8899"))
DASHBOARD_HOST = os.getenv("DASHBOARD_HOST", "0.0.0.0")
