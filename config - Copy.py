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

# FIX: LightweightCharts (the frontend charting library) displays
# whatever timestamp we give it as UTC - it does NOT convert to the
# viewer's local timezone. Since NSE data should read as Indian
# market hours (9:15 AM - 3:30 PM IST) on the chart, we shift
# timestamps sent to the frontend by this offset so the library's
# "UTC" display ends up showing correct IST wall-clock time.
IST_OFFSET_SECONDS = 19800  # 5 hours 30 minutes

# ==========================
# SIGNAL HISTORY (server-side persistence)
# ==========================

# The server checks for signal changes on its own in the
# background, independent of any browser being open, and saves
# them here - so history keeps recording even with no dashboard
# tab open, and survives page reloads / server restarts.
SIGNAL_HISTORY_FILE = "signal_history.json"

SIGNAL_HISTORY_MAX = 50

SIGNAL_CHECK_INTERVAL_SECONDS = 15

# ==========================
# PCR / NSE OPTION CHAIN
# ==========================

NSE_BASE_URL = "https://www.nseindia.com"

PCR_SYMBOL = "NIFTY"

# Don't hit NSE more often than this - it rate-limits/blocks
# aggressive polling, and the dashboard's 5s auto-refresh is far
# too frequent for a Playwright-driven scrape.
PCR_CACHE_SECONDS = 30

# ==========================
# ANGEL ONE SMARTAPI (for the PCR number specifically - more
# reliable than NSE scraping since it's a proper authenticated
# API, not a browser-automation workaround)
# ==========================

# Saved locally via the dashboard's Settings panel - NEVER commit
# this file or share it. It holds your API key, client code, MPIN,
# and TOTP secret in plain JSON on your own machine.
ANGEL_CREDENTIALS_FILE = "angel_credentials.json"
