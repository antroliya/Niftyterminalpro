"""
=========================================
NiftyTerminal Pro v3
angel_market_data.py

Two things, both sourced from Angel One
SmartAPI, both needing a lookup in Angel's
public Scrip Master file to find instrument
tokens first:

1. Option Chain OI (Call OI / Put OI per
   strike, for the "Option Chain (Total)"
   card and Max Pain) - Angel doesn't expose
   a single option-chain endpoint like NSE
   does, so this batches quote calls (FULL
   mode) across every NIFTY strike for the
   nearest expiry and aggregates.

2. NIFTY futures Volume (for the main
   candlestick chart) - the NIFTY INDEX
   itself has no real traded volume (it's
   not directly tradable), so we use its
   nearest-expiry futures contract's actual
   traded volume as a proxy, via Angel's
   historical candle API.

Both share the same logged-in AngelClient
session rather than logging in separately.
=========================================
"""

import os
import time
import json
import requests
from datetime import datetime, timedelta

SCRIP_MASTER_URL = (
    "https://margincalculator.angelbroking.com"
    "/OpenAPI_File/files/OpenAPIScripMaster.json"
)

SCRIP_MASTER_CACHE_FILE = "angel_scrip_master_nifty.json"

# The full scrip master is refreshed once a day by Angel - no need
# to re-download more often than that.
SCRIP_MASTER_CACHE_HOURS = 20

QUOTE_URL = (
    "https://apiconnect.angelbroking.com"
    "/rest/secure/angelbroking/market/v1/quote/"
)

HISTORICAL_URL = (
    "https://apiconnect.angelbroking.com"
    "/rest/secure/angelbroking/historical/v1/getCandleData"
)

# Angel's quote API accepts a limited number of tokens per request -
# batching keeps us safely under that.
QUOTE_BATCH_SIZE = 50

REQUEST_TIMEOUT_SECONDS = 20
SCRIP_MASTER_DOWNLOAD_TIMEOUT_SECONDS = 60

# The chart polls /api/candles every 5s, but there's no need to hit
# Angel's historical API that often - 5-minute candles' volume
# doesn't change that fast, and it avoids rate limits.
VOLUME_CACHE_SECONDS = 60


class AngelMarketData:

    def __init__(self, client):

        self._client = client
        self._scrip_cache = None  # in-memory, filtered to NIFTY rows

        self._volume_cache = None
        self._volume_cache_time = 0

        # FIX: Angel One's quote API only gives CURRENT open interest,
        # not change-in-OI like NSE's does. We approximate it
        # ourselves by remembering each strike's OI the first time we
        # see it each day (our own "baseline"), then reporting the
        # difference from that on later calls. Resets automatically
        # when the calendar date changes. Note this is "change since
        # we started tracking today" (roughly since the server was
        # last (re)started, or first PCR fetch of the day) - not
        # exactly "change since yesterday's close" like NSE shows,
        # since we don't have yesterday's closing OI to compare
        # against.
        self._oi_baseline = {}
        self._oi_baseline_date = None

    # ==========================
    # SCRIP MASTER
    # ==========================

    def _load_scrip_master(self):

        if self._scrip_cache is not None:
            return self._scrip_cache

        if os.path.exists(SCRIP_MASTER_CACHE_FILE):

            age_hours = (
                time.time() - os.path.getmtime(SCRIP_MASTER_CACHE_FILE)
            ) / 3600

            if age_hours < SCRIP_MASTER_CACHE_HOURS:
                try:
                    with open(SCRIP_MASTER_CACHE_FILE, "r") as f:
                        self._scrip_cache = json.load(f)
                        return self._scrip_cache
                except (json.JSONDecodeError, OSError):
                    pass

        # Download fresh copy. The full file is tens of MB / 100k+
        # rows across every exchange - filter down to just NIFTY
        # option/future rows before caching, since that's all we
        # ever need here.
        response = requests.get(
            SCRIP_MASTER_URL,
            timeout=SCRIP_MASTER_DOWNLOAD_TIMEOUT_SECONDS
        )
        response.raise_for_status()

        all_rows = response.json()

        filtered = [
            row for row in all_rows
            if row.get("name") == "NIFTY"
            and row.get("exch_seg") == "NFO"
            and row.get("instrumenttype") in ("OPTIDX", "FUTIDX")
        ]

        with open(SCRIP_MASTER_CACHE_FILE, "w") as f:
            json.dump(filtered, f)

        self._scrip_cache = filtered

        return filtered

    @staticmethod
    def _nearest_expiry(rows, instrument_type):

        today = datetime.now().date()

        candidates = set()

        for row in rows:

            if row.get("instrumenttype") != instrument_type:
                continue

            expiry_str = row.get("expiry")

            if not expiry_str:
                continue

            try:
                expiry_date = datetime.strptime(
                    expiry_str, "%d%b%Y"
                ).date()
            except ValueError:
                continue

            if expiry_date >= today:
                candidates.add(expiry_date)

        if not candidates:
            return None

        return min(candidates)

    # ==========================
    # OPTION CHAIN OI
    # ==========================

    def get_option_chain_oi(self):
        """
        Returns {"strikes": [...], "expiry": "..."} for the nearest
        NIFTY weekly options expiry, using Angel One's FULL-mode
        quote API to get each strike's Call/Put open interest.

        call_change_oi/put_change_oi are self-computed (see
        __init__) since Angel's quote API only gives current OI, not
        a change-in-OI field like NSE's does.
        """

        rows = self._load_scrip_master()

        expiry_date = self._nearest_expiry(rows, "OPTIDX")

        if expiry_date is None:
            raise RuntimeError(
                "No upcoming NIFTY option expiry found in scrip master."
            )

        expiry_str = expiry_date.strftime("%d%b%Y").upper()

        # token -> (strike, "CE"/"PE")
        token_meta = {}

        for row in rows:

            if (
                row.get("instrumenttype") != "OPTIDX"
                or row.get("expiry") != expiry_str
            ):
                continue

            symbol = row.get("symbol", "")
            token = row.get("token")

            if symbol.endswith("CE"):
                opt_type = "CE"
            elif symbol.endswith("PE"):
                opt_type = "PE"
            else:
                continue

            try:
                strike = float(row.get("strike", "-1")) / 100.0
            except (TypeError, ValueError):
                continue

            if strike <= 0:
                continue

            token_meta[token] = (strike, opt_type)

        if not token_meta:
            raise RuntimeError(
                f"No NIFTY option strikes found for expiry {expiry_str}."
            )

        tokens = list(token_meta.keys())

        self._client.ensure_session()

        strikes_map = {}  # strike -> {"call_oi":.., "put_oi":..}

        for i in range(0, len(tokens), QUOTE_BATCH_SIZE):

            batch = tokens[i:i + QUOTE_BATCH_SIZE]

            response = requests.post(
                QUOTE_URL,
                json={
                    "mode": "FULL",
                    "exchangeTokens": {"NFO": batch}
                },
                headers=self._client.auth_headers(),
                timeout=REQUEST_TIMEOUT_SECONDS
            )

            if response.status_code == 403:
                # FIX: same flaky-rate-limit quirk as the other Angel
                # One calls in this app - one retry after a short
                # wait clears it most of the time.
                time.sleep(2)

                response = requests.post(
                    QUOTE_URL,
                    json={
                        "mode": "FULL",
                        "exchangeTokens": {"NFO": batch}
                    },
                    headers=self._client.auth_headers(),
                    timeout=REQUEST_TIMEOUT_SECONDS
                )

            # FIX: same as the historical-data call below - surface
            # Angel's actual error body instead of just a generic
            # "403 Client Error".
            if not response.ok:
                try:
                    body = response.json()
                except Exception:
                    body = response.text

                raise RuntimeError(
                    f"Angel One quote request failed "
                    f"(HTTP {response.status_code}): {body}"
                )

            data = response.json()

            if not data.get("status"):
                raise RuntimeError(
                    f"Angel One quote fetch failed: {data.get('message')}"
                )

            for item in data.get("data", {}).get("fetched", []):

                token = item.get("symbolToken")
                oi = item.get("opnInterest", 0) or 0

                if token not in token_meta:
                    continue

                strike, opt_type = token_meta[token]

                if strike not in strikes_map:
                    strikes_map[strike] = {"call_oi": 0, "put_oi": 0}

                if opt_type == "CE":
                    strikes_map[strike]["call_oi"] = oi
                else:
                    strikes_map[strike]["put_oi"] = oi

        # FIX: reset the baseline when the date changes, and record
        # today's first-seen OI per strike as that baseline the
        # first time we get here each day.
        today = datetime.now().date().isoformat()

        if self._oi_baseline_date != today:
            self._oi_baseline = {}
            self._oi_baseline_date = today

        strikes = []

        for strike, values in sorted(strikes_map.items()):

            if strike not in self._oi_baseline:
                self._oi_baseline[strike] = {
                    "call_oi": values["call_oi"],
                    "put_oi": values["put_oi"]
                }

            baseline = self._oi_baseline[strike]

            strikes.append({
                "strike": strike,
                "call_oi": values["call_oi"],
                "put_oi": values["put_oi"],
                "call_change_oi": values["call_oi"] - baseline["call_oi"],
                "put_change_oi": values["put_oi"] - baseline["put_oi"]
            })

        return {"strikes": strikes, "expiry": expiry_str}

    # ==========================
    # FUTURES VOLUME
    # ==========================

    def get_futures_volume_map(self, days_back=5, interval="FIVE_MINUTE"):
        """
        Returns {epoch_seconds: volume} for NIFTY's nearest-expiry
        futures contract, covering the last `days_back` days. Used
        as a volume proxy for the chart since the NIFTY index itself
        has no real traded volume. Cached for VOLUME_CACHE_SECONDS.
        """

        now = time.time()

        if (
            self._volume_cache is not None
            and (now - self._volume_cache_time) < VOLUME_CACHE_SECONDS
        ):
            return self._volume_cache

        volume_map = self._fetch_futures_volume_map(days_back, interval)

        self._volume_cache = volume_map
        self._volume_cache_time = now

        return volume_map

    def _fetch_futures_volume_map(self, days_back, interval):

        rows = self._load_scrip_master()

        expiry_date = self._nearest_expiry(rows, "FUTIDX")

        if expiry_date is None:
            raise RuntimeError(
                "No upcoming NIFTY futures expiry found in scrip master."
            )

        expiry_str = expiry_date.strftime("%d%b%Y").upper()

        token = None

        for row in rows:
            if (
                row.get("instrumenttype") == "FUTIDX"
                and row.get("expiry") == expiry_str
            ):
                token = row.get("token")
                break

        if token is None:
            raise RuntimeError("Could not find a NIFTY futures token.")

        self._client.ensure_session()

        to_date = datetime.now()
        from_date = to_date - timedelta(days=days_back)

        response = requests.post(
            HISTORICAL_URL,
            json={
                "exchange": "NFO",
                "symboltoken": token,
                "interval": interval,
                "fromdate": from_date.strftime("%Y-%m-%d %H:%M"),
                "todate": to_date.strftime("%Y-%m-%d %H:%M")
            },
            headers=self._client.auth_headers(),
            timeout=REQUEST_TIMEOUT_SECONDS
        )

        if response.status_code == 403:
            # FIX: Angel One's own SmartAPI forum has many reports of
            # "exceeding access rate" firing randomly even well under
            # their documented limit - same quirk already handled for
            # the PCR call in angel_client.py. A short wait + one
            # retry clears it most of the time.
            time.sleep(2)

            response = requests.post(
                HISTORICAL_URL,
                json={
                    "exchange": "NFO",
                    "symboltoken": token,
                    "interval": interval,
                    "fromdate": from_date.strftime("%Y-%m-%d %H:%M"),
                    "todate": to_date.strftime("%Y-%m-%d %H:%M")
                },
                headers=self._client.auth_headers(),
                timeout=REQUEST_TIMEOUT_SECONDS
            )

        # FIX: raise_for_status() alone only gives a generic "403
        # Client Error" - Angel One's response body has the actual
        # errorcode/message that pinpoints the real cause. Surface
        # that instead of guessing blindly (same fix already applied
        # to the PCR call in angel_client.py).
        if not response.ok:
            try:
                body = response.json()
            except Exception:
                body = response.text

            raise RuntimeError(
                f"Angel One historical data request failed "
                f"(HTTP {response.status_code}): {body}"
            )

        data = response.json()

        if not data.get("status"):
            raise RuntimeError(
                f"Angel One historical data fetch failed: "
                f"{data.get('message')}"
            )

        volume_map = {}

        for row in data.get("data", []):

            # row = ["2024-01-02T09:15:00+05:30", open, high, low, close, volume]
            try:
                dt = datetime.fromisoformat(row[0])
                volume_map[int(dt.timestamp())] = row[5]
            except (ValueError, IndexError, TypeError):
                continue

        return volume_map
