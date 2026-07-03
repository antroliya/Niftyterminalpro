"""
=========================================
NiftyTerminal Pro v3
config.py
=========================================
"""

# ==========================
# SERVER
# ==========================

HOST = "127.0.0.1"
PORT = 8765

# ==========================
# APP
# ==========================

APP_NAME = "NiftyTerminal Pro"

APP_VERSION = "3.0"

REFRESH_SECONDS = 5

# ==========================
# YAHOO FINANCE
# ==========================

YAHOO_BASE_URL = "https://query1.finance.yahoo.com"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/138.0 Safari/537.36"
)

HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "application/json"
}

# ==========================
# MARKET
# ==========================

DEFAULT_SYMBOL = "^NSEI"

DEFAULT_INTERVAL = "5m"

DEFAULT_RANGE = "5d"