"""
=========================================
NiftyTerminal Pro v3
angel_client.py

Fetches the PCR number from Angel One's
SmartAPI (a proper authenticated API) as a
more reliable alternative to NSE scraping.

Only handles PCR - Angel One's API doesn't
expose strike-level option-chain OI, so Max
Pain and the Option Chain (Total) card still
come from pcr_worker.py's NSE scrape (see
pcr.py, which merges both sources).

Credentials are read from ANGEL_CREDENTIALS_FILE
(a local JSON file saved via the dashboard's
Settings panel - never commit or share it).
=========================================
"""

import os
import re
import json
import time
import uuid

import requests
import pyotp

from config import ANGEL_CREDENTIALS_FILE

LOGIN_URL = (
    "https://apiconnect.angelbroking.com"
    "/rest/auth/angelbroking/user/v1/loginByPassword"
)

PCR_URL = (
    "https://apiconnect.angelbroking.com"
    "/rest/secure/angelbroking/marketData/v1/putCallRatio"
)

REQUEST_TIMEOUT_SECONDS = 15


def _get_public_ip():
    """
    Some Angel One endpoints (like PCR) validate the
    X-ClientPublicIP header more strictly than others - a
    hardcoded placeholder like 127.0.0.1 can cause a 403 even
    though login itself succeeds. Fetching the real one avoids that.
    """

    try:
        response = requests.get("https://api.ipify.org", timeout=5)
        ip = response.text.strip()

        # Sanity check it's actually IPv4-shaped before trusting it -
        # some network setups (proxies, blocked hosts) can return an
        # HTML/text error page with a 200 status instead of raising.
        if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", ip):
            return ip

        return "127.0.0.1"

    except Exception:
        return "127.0.0.1"


def _get_mac_address():

    mac_num = uuid.getnode()

    return ":".join(
        f"{(mac_num >> ele) & 0xff:02x}"
        for ele in range(40, -8, -8)
    )


class AngelClient:

    def __init__(self):

        self._jwt_token = None
        self._feed_token = None
        self._api_key = None
        self._client_code = None
        self._login_date = None  # Angel sessions expire at midnight

        # Fetched once and reused - no need to hit ipify.org on
        # every single request.
        self._public_ip = None
        self._mac_address = _get_mac_address()

    # ==========================
    # CREDENTIALS
    # ==========================

    @staticmethod
    def _load_credentials():

        if not os.path.exists(ANGEL_CREDENTIALS_FILE):
            return None

        try:
            with open(ANGEL_CREDENTIALS_FILE, "r") as f:
                return json.load(f)

        except (json.JSONDecodeError, OSError):
            return None

    @staticmethod
    def save_credentials(api_key, client_code, mpin, totp_secret):

        creds = {
            "api_key": api_key,
            "client_code": client_code,
            "mpin": mpin,
            "totp_secret": totp_secret
        }

        with open(ANGEL_CREDENTIALS_FILE, "w") as f:
            json.dump(creds, f)

    @staticmethod
    def is_configured():

        creds = AngelClient._load_credentials()

        return creds is not None and all(
            creds.get(k)
            for k in ("api_key", "client_code", "mpin", "totp_secret")
        )

    # ==========================
    # AUTH
    # ==========================

    def _headers(self, jwt_token=None):
        """
        Angel One's own docs/endpoints aren't fully consistent about
        header naming across API versions (some examples use
        X-PrivateKey, others use x-api-key/x-client-code/x-feed-token
        for the same purpose) - sending both covers either
        convention safely, since unrecognized headers are ignored.

        FIX: X-ClientPublicIP/X-MACAddress were hardcoded placeholders
        (127.0.0.1 / 00:00:00:00:00:00). Login accepted that, but the
        PCR endpoint specifically rejected it with a 403 - some
        endpoints validate these more strictly. Using real values
        fixes that.
        """

        if self._public_ip is None:
            self._public_ip = _get_public_ip()

        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-UserType": "USER",
            "X-SourceID": "WEB",
            "X-ClientLocalIP": "127.0.0.1",
            "X-ClientPublicIP": self._public_ip,
            "X-MACAddress": self._mac_address,
            "X-PrivateKey": self._api_key or "",
            "x-api-key": self._api_key or "",
            "x-client-code": self._client_code or "",
            "x-feed-token": self._feed_token or ""
        }

        if jwt_token:
            headers["Authorization"] = f"Bearer {jwt_token}"

        return headers

    def _login(self):

        creds = self._load_credentials()

        if not creds:
            raise RuntimeError(
                "Angel One is not configured yet - add your API key, "
                "client code, MPIN and TOTP secret in Settings."
            )

        self._api_key = creds["api_key"]
        self._client_code = creds["client_code"]

        totp_code = pyotp.TOTP(creds["totp_secret"]).now()

        response = requests.post(
            LOGIN_URL,
            json={
                "clientcode": creds["client_code"],
                "password": creds["mpin"],
                "totp": totp_code
            },
            headers=self._headers(),
            timeout=REQUEST_TIMEOUT_SECONDS
        )

        response.raise_for_status()

        data = response.json()

        if not data.get("status"):
            raise RuntimeError(
                f"Angel One login failed: {data.get('message')}"
            )

        self._jwt_token = data["data"]["jwtToken"]
        self._feed_token = data["data"].get("feedToken")
        self._login_date = time.strftime("%Y-%m-%d")

    def _ensure_session(self):

        today = time.strftime("%Y-%m-%d")

        # Angel One sessions expire at midnight, so a fresh login is
        # needed once per calendar day (or if we've never logged in).
        if self._jwt_token is None or self._login_date != today:
            self._login()

    # ==========================
    # PUBLIC SESSION ACCESSORS
    # (used by angel_market_data.py, which shares this same logged-in
    # session rather than logging in separately)
    # ==========================

    def ensure_session(self):
        self._ensure_session()

    def auth_headers(self):
        return self._headers(self._jwt_token)

    # ==========================
    # PCR
    # ==========================

    def get_pcr(self, symbol_prefix="NIFTY"):
        """
        Returns the current NIFTY index PCR as a float, or None if
        it isn't found in Angel's response for some reason.
        """

        self._ensure_session()

        response = requests.get(
            PCR_URL,
            headers=self._headers(self._jwt_token),
            timeout=REQUEST_TIMEOUT_SECONDS
        )

        if response.status_code == 401:
            # Token might have expired/been invalidated - retry once
            # after a fresh login before giving up.
            self._login()

            response = requests.get(
                PCR_URL,
                headers=self._headers(self._jwt_token),
                timeout=REQUEST_TIMEOUT_SECONDS
            )

        if response.status_code == 403:
            # FIX: Angel One's own SmartAPI forum has many reports
            # (including recent ones) of "exceeding access rate"
            # firing randomly even well under their documented
            # limit - it's a known quirk on their end, not just a
            # pacing bug on ours. A short wait + one retry clears it
            # most of the time.
            time.sleep(2)

            response = requests.get(
                PCR_URL,
                headers=self._headers(self._jwt_token),
                timeout=REQUEST_TIMEOUT_SECONDS
            )

        # FIX: response.raise_for_status() alone only gives a generic
        # "403 Client Error" message - Angel One's response body has
        # the actual errorcode/message that pinpoints the real cause
        # (e.g. permission/app-type issues). Surface that instead of
        # guessing blindly.
        if not response.ok:
            try:
                body = response.json()
            except Exception:
                body = response.text

            raise RuntimeError(
                f"Angel One PCR request failed "
                f"(HTTP {response.status_code}): {body}"
            )

        data = response.json()

        if not data.get("status"):
            raise RuntimeError(
                f"Angel One PCR fetch failed: {data.get('message')}"
            )

        # Angel maps each underlying's PCR to its near-month futures
        # symbol, e.g. "NIFTY25JAN24FUT" - match that pattern exactly
        # so we don't accidentally grab "NIFTYBANK..." or similar.
        pattern = re.compile(
            rf"^{re.escape(symbol_prefix)}\d{{2}}[A-Z]{{3}}\d{{2}}FUT$"
        )

        for item in data.get("data", []):
            if pattern.match(item.get("tradingSymbol", "")):
                return float(item["pcr"])

        return None
