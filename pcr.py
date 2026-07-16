"""
=========================================
NiftyTerminal Pro v3
pcr.py

Put-Call Ratio (PCR) engine - hybrid data
sources:
  - PCR number: Angel One SmartAPI (a
    proper authenticated API, more reliable
    than scraping)
  - Total Call/Put OI, Max Pain, ATM strike:
    NSE's option-chain-indices API, scraped
    via pcr_worker.py (see that file's
    docstring for why it's a separate
    process). Angel One doesn't expose
    strike-level OI, so these still need
    NSE's data.

If Angel One isn't configured yet or its
call fails, the PCR value falls back to the
one derived from NSE's data, so the
dashboard still works either way.

Both sources are cached for PCR_CACHE_SECONDS
so the dashboard's frequent auto-refresh
doesn't hammer either one.
=========================================
"""

import sys
import json
import time
import asyncio
import subprocess
from concurrent.futures import ThreadPoolExecutor

from config import PCR_SYMBOL, PCR_CACHE_SECONDS
from angel_client import AngelClient
from angel_market_data import AngelMarketData

WORKER_SCRIPT = "pcr_worker.py"
WORKER_TIMEOUT_SECONDS = 90

# If NSE fails this many times in a row, stop trying it for a while
# (NSE_BACKOFF_SECONDS) instead of spending 60-90s on every single
# refresh cycle waiting for a connection that keeps timing out. This
# also prevents refresh cycles from overlapping (a slow/hung NSE call
# was causing the NEXT cycle to start before the previous one
# finished, firing multiple concurrent requests at Angel One and
# tripping its rate limit).
NSE_FAILURE_THRESHOLD = 3
NSE_BACKOFF_SECONDS = 600  # 10 minutes


class PCREngine:

    def __init__(self):

        self._cache = None
        self._cache_time = 0

        # A single dedicated worker thread runs subprocess.run()
        # (NSE scrape) and Angel One's blocking `requests` calls -
        # neither touches asyncio's own machinery, so both work
        # regardless of which event loop policy app.py has set.
        self._executor = ThreadPoolExecutor(max_workers=2)

        self._angel = AngelClient()
        self._angel_market = AngelMarketData(self._angel)

        # FIX: serializes get_pcr() so a slow/hung call (e.g. NSE
        # timing out for 60-90s) can't overlap with the next
        # scheduled refresh - overlapping calls were firing multiple
        # concurrent Angel One requests and tripping its rate limit.
        self._lock = asyncio.Lock()

        self._nse_consecutive_failures = 0
        self._nse_backoff_until = 0

    # ==========================
    # WORKER PROCESS
    # ==========================

    def _run_worker(self, symbol):

        result = subprocess.run(
            [sys.executable, WORKER_SCRIPT, symbol],
            capture_output=True,
            text=True,
            timeout=WORKER_TIMEOUT_SECONDS
        )

        if result.returncode != 0:
            raise RuntimeError(
                f"PCR worker failed: {result.stderr.strip()}"
            )

        return json.loads(result.stdout)

    # ==========================
    # COMPUTE (pure Python, no I/O)
    # ==========================

    @staticmethod
    def _compute_max_pain(strikes):
        """
        Max Pain = the strike price at which option WRITERS
        (sellers) collectively lose the least money if the
        underlying expires there - i.e. the strike that minimizes
        total payout to option holders.
        """

        if not strikes:
            return None

        best_strike = None
        best_payout = None

        for candidate in strikes:

            candidate_strike = candidate["strike"]

            payout = 0

            for s in strikes:

                k = s["strike"]

                payout += max(candidate_strike - k, 0) * s["call_oi"]
                payout += max(k - candidate_strike, 0) * s["put_oi"]

            if best_payout is None or payout < best_payout:
                best_payout = payout
                best_strike = candidate_strike

        return best_strike

    @staticmethod
    def _get_atm_strike(strikes, underlying_value):

        if not strikes or underlying_value is None:
            return None

        return min(
            strikes,
            key=lambda s: abs(s["strike"] - underlying_value)
        )

    @staticmethod
    def _compute_pcr(raw):

        records = raw.get("records", {})
        data = records.get("data", [])

        total_call_oi = 0
        total_put_oi = 0

        total_call_change_oi = 0
        total_put_change_oi = 0

        strikes = []

        for row in data:

            ce = row.get("CE")
            pe = row.get("PE")

            call_oi = ce["openInterest"] if ce else 0
            put_oi = pe["openInterest"] if pe else 0

            call_change_oi = ce["changeinOpenInterest"] if ce else 0
            put_change_oi = pe["changeinOpenInterest"] if pe else 0

            total_call_oi += call_oi
            total_put_oi += put_oi

            total_call_change_oi += call_change_oi
            total_put_change_oi += put_change_oi

            strikes.append({
                "strike": row.get("strikePrice"),
                "call_oi": call_oi,
                "put_oi": put_oi,
                "call_change_oi": call_change_oi,
                "put_change_oi": put_change_oi
            })

        pcr = (
            round(total_put_oi / total_call_oi, 3)
            if total_call_oi > 0 else None
        )

        underlying_value = records.get("underlyingValue")

        max_pain = PCREngine._compute_max_pain(strikes)

        atm = PCREngine._get_atm_strike(strikes, underlying_value)

        return {
            "underlying_value": underlying_value,
            "total_call_oi": total_call_oi,
            "total_put_oi": total_put_oi,
            "total_call_change_oi": total_call_change_oi,
            "total_put_change_oi": total_put_change_oi,
            "pcr": pcr,
            "max_pain": max_pain,
            "atm": atm,
            "strikes": strikes,
            "timestamp": int(time.time())
        }

    # ==========================
    # PUBLIC API
    # ==========================

    async def get_pcr(self, symbol=None, force_refresh=False):

        symbol = symbol or PCR_SYMBOL

        now = time.time()

        cache_is_fresh = (
            self._cache is not None
            and (now - self._cache_time) < PCR_CACHE_SECONDS
        )

        if not force_refresh and cache_is_fresh:
            return self._cache

        # Serializes get_pcr() so a slow/hung call can't overlap with
        # the next scheduled refresh - overlapping calls were firing
        # multiple concurrent Angel One requests and tripping its
        # rate limit.
        async with self._lock:

            now = time.time()

            cache_is_fresh = (
                self._cache is not None
                and (now - self._cache_time) < PCR_CACHE_SECONDS
            )

            if not force_refresh and cache_is_fresh:
                return self._cache

            loop = asyncio.get_event_loop()

            empty_result = {
                "underlying_value": None,
                "total_call_oi": 0,
                "total_put_oi": 0,
                "total_call_change_oi": 0,
                "total_put_change_oi": 0,
                "pcr": None,
                "max_pain": None,
                "atm": None,
                "strikes": [],
                "timestamp": int(time.time())
            }

            result = None
            source = None

            # FIX: Angel One's option-chain OI (via Scrip Master +
            # batched quote calls) is tried FIRST now, when
            # configured - it's a proper authenticated API and
            # doesn't depend on NSE cooperating at all. NSE scraping
            # is now only a fallback for people without Angel One
            # set up.
            if AngelClient.is_configured():

                try:
                    oi_data = await loop.run_in_executor(
                        self._executor,
                        self._angel_market.get_option_chain_oi
                    )

                    result = self._compute_pcr({
                        "records": {
                            "data": [
                                {
                                    "strikePrice": s["strike"],
                                    "CE": {
                                        "openInterest": s["call_oi"],
                                        "changeinOpenInterest": s["call_change_oi"]
                                    },
                                    "PE": {
                                        "openInterest": s["put_oi"],
                                        "changeinOpenInterest": s["put_change_oi"]
                                    }
                                }
                                for s in oi_data["strikes"]
                            ]
                        }
                    })

                    source = "angel_one"

                except Exception as e:
                    print(f"[pcr] Angel One option chain fetch failed: {e}")

            # Fall back to NSE only if Angel One isn't configured, or
            # its option chain fetch failed above.
            if result is None:

                nse_in_backoff = now < self._nse_backoff_until

                if nse_in_backoff:
                    # Skip NSE entirely while backing off - avoids
                    # spending 60-90s on a connection we already know
                    # will time out.
                    result = dict(empty_result)

                else:
                    try:
                        raw = await loop.run_in_executor(
                            self._executor, self._run_worker, symbol
                        )
                        result = self._compute_pcr(raw)

                        self._nse_consecutive_failures = 0
                        source = "nse"

                    except Exception as e:
                        print(f"[pcr] NSE scrape failed: {e}")

                        self._nse_consecutive_failures += 1

                        if self._nse_consecutive_failures >= NSE_FAILURE_THRESHOLD:
                            self._nse_backoff_until = (
                                time.time() + NSE_BACKOFF_SECONDS
                            )
                            print(
                                f"[pcr] NSE failed {self._nse_consecutive_failures} "
                                f"times in a row - pausing NSE attempts for "
                                f"{NSE_BACKOFF_SECONDS // 60} minutes"
                            )

                        result = dict(empty_result)

            result["pcr_source"] = source or "nse"

            # The dedicated putCallRatio endpoint is still the
            # preferred PCR NUMBER specifically (it's Angel's own
            # official calculation) - overrides whatever PCR value
            # came from the option-chain OI above, when available.
            if AngelClient.is_configured():

                try:
                    angel_pcr = await loop.run_in_executor(
                        self._executor, self._angel.get_pcr, symbol
                    )

                    if angel_pcr is not None:
                        result["pcr"] = angel_pcr
                        result["pcr_source"] = "angel_one"

                except Exception as e:
                    print(f"[pcr] Angel One PCR fetch failed: {e}")

            self._cache = result
            self._cache_time = time.time()

            return result

    async def close(self):
        self._executor.shutdown(wait=False)

    def get_cached(self):
        """
        Returns whatever PCR/OI data is currently cached, WITHOUT
        triggering a fetch - None if nothing has been fetched yet.
        Used by the signal engine so it never has to wait on a slow
        NSE/Angel One call just to generate a BUY/SELL signal; it
        simply skips PCR confirmation until the next background
        refresh populates the cache.
        """
        return self._cache
