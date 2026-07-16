"""
=========================================
NiftyTerminal Pro v3
market.py
=========================================
"""

import time
import pandas as pd
import asyncio
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor

from yahoo import YahooAPI
from indicators import Indicators
from signals import SignalEngine
from config import (
    IST_OFFSET_SECONDS,
    SUPPORTED_INTERVALS,
    DEFAULT_INTERVAL
)
from angel_client import AngelClient
from angel_market_data import AngelMarketData

VIX_CACHE_SECONDS = 60
VIX_SYMBOL = "^INDIAVIX"


class MarketEngine:

    def __init__(self, pcr_engine=None):
        self.api = YahooAPI()

        # NIFTY the index has no real traded volume (see
        # get_candles) - when Angel One is configured, we overlay
        # its NIFTY futures volume as a proxy instead. Angel's
        # client is blocking (`requests`), so it runs in a thread.
        self._angel = AngelClient()
        self._angel_market = AngelMarketData(self._angel)
        self._executor = ThreadPoolExecutor(max_workers=1)

        # Used to pull already-cached PCR/OI data as a confirmation
        # signal (see signals.py) - optional so MarketEngine still
        # works standalone (e.g. in tests) without a PCREngine.
        self._pcr_engine = pcr_engine

        # A single, STATEFUL SignalEngine instance (not static
        # methods anymore) - it needs to remember recent signals to
        # do whipsaw/persistence filtering across calls.
        self._signal_engine = SignalEngine()

        self._vix_cache = None
        self._vix_cache_time = 0

    async def _get_vix(self):
        """
        India VIX level, cached for VIX_CACHE_SECONDS - it doesn't
        need to be as fresh as price data, and this avoids an extra
        Yahoo call on every single signal refresh.
        """

        now = time.time()

        if (
            self._vix_cache is not None
            and (now - self._vix_cache_time) < VIX_CACHE_SECONDS
        ):
            return self._vix_cache

        try:
            vix_quote = await self.api.last_price(VIX_SYMBOL)
            self._vix_cache = vix_quote["price"]
            self._vix_cache_time = now

        except Exception as e:
            print(f"[market] India VIX fetch failed: {e}")
            # Keep serving the last known value (even if stale)
            # rather than losing this confirmation signal entirely
            # over one failed request.

        return self._vix_cache

    @staticmethod
    def _compute_mtf_trend(df):
        """
        Resamples the 5-minute candles up to 15-minute candles and
        checks EMA20 vs EMA50 alignment there too - used in
        signals.py as a "does the bigger picture agree" check.
        Returns "BULLISH" / "BEARISH" / "NEUTRAL", or None if
        there isn't enough data yet to compute it meaningfully.
        """

        try:
            idx = pd.to_datetime(df["Timestamp"], unit="s")

            resampled = df.copy()
            resampled.index = idx

            ohlc = resampled.resample("15min").agg({
                "Open": "first",
                "High": "max",
                "Low": "min",
                "Close": "last"
            }).dropna()

            if len(ohlc) < 50:
                return None

            ema20 = ohlc["Close"].ewm(span=20, adjust=False).mean()
            ema50 = ohlc["Close"].ewm(span=50, adjust=False).mean()

            if ema20.iloc[-1] > ema50.iloc[-1]:
                return "BULLISH"

            if ema20.iloc[-1] < ema50.iloc[-1]:
                return "BEARISH"

            return "NEUTRAL"

        except Exception as e:
            print(f"[market] Multi-timeframe trend calc failed: {e}")
            return None

    async def analyse(self, symbol="^NSEI"):

        data = await self.api.chart(symbol)

        result = data["chart"]["result"][0]
        quote = result["indicators"]["quote"][0]
        timestamps = result["timestamp"]

        # FIX: same alignment bug as get_candles - Timestamp is now a
        # real DataFrame column so it stays in sync with price data
        # through dropna/reset_index, instead of a separate array
        # that silently drifted out of sync with df.iloc[i] whenever
        # any row got dropped. Also restricts dropna to price columns
        # so a null Volume (which Yahoo does return sometimes) no
        # longer discards an otherwise-valid candle.
        df = pd.DataFrame({
            "Timestamp": timestamps,
            "Open": quote["open"],
            "High": quote["high"],
            "Low": quote["low"],
            "Close": quote["close"],
            "Volume": quote["volume"]
        })

        df = df.dropna(subset=["Open", "High", "Low", "Close"])
        df = df.reset_index(drop=True)

        df["Volume"] = df["Volume"].fillna(0)

        # FIX: this df's Volume column was always 0 (Yahoo's index
        # volume - same limitation covered in get_candles), which
        # silently made the Volume Confirmation layer in signals.py
        # inert. Overlay Angel One's NIFTY futures volume here too,
        # same as get_candles does, so that layer has real data to
        # work with. AngelMarketData caches this internally (60s),
        # so calling it from both places doesn't double the actual
        # API traffic.
        if AngelClient.is_configured():
            try:
                volume_map = await asyncio.get_event_loop().run_in_executor(
                    self._executor,
                    self._angel_market.get_futures_volume_map
                )

                df["Volume"] = df["Timestamp"].apply(
                    lambda t: volume_map.get(int(t))
                ).combine_first(df["Volume"])

            except Exception as e:
                print(f"[market] Angel One volume overlay for signal failed: {e}")

        df = Indicators.add_all(df)

        pcr_data = (
            self._pcr_engine.get_cached() if self._pcr_engine else None
        )

        mtf_trend = self._compute_mtf_trend(df)

        vix_level = await self._get_vix()

        # IST_OFFSET_SECONDS trick (same one used for chart display):
        # shift the epoch, then read it back out as if it were UTC -
        # gives correct IST wall-clock time regardless of what
        # timezone the server OS itself is set to.
        ist_dt = datetime.fromtimestamp(
            timestamps[-1] + IST_OFFSET_SECONDS, tz=timezone.utc
        )

        context = {
            "mtf_trend": mtf_trend,
            "vix_level": vix_level,
            "ist_hour": ist_dt.hour,
            "ist_minute": ist_dt.minute
        }

        signal = self._signal_engine.generate(
            df, pcr_data=pcr_data, context=context
        )

        trend = SignalEngine.compute_trend(df)

        price = float(df.iloc[-1]["Close"])

        # Day's +/- change vs previous close, for the NIFTY PRICE
        # card. meta.previousClose is Yahoo's own field for the
        # prior session's close - same one used elsewhere for
        # accuracy (see get_candles's previous_close).
        meta = result.get("meta", {})

        prev_close_raw = (
            meta.get("previousClose")
            or meta.get("chartPreviousClose")
        )

        if prev_close_raw:
            previous_close = float(prev_close_raw)
            change = round(price - previous_close, 2)
            change_percent = round((change / previous_close) * 100, 2)
        else:
            change = None
            change_percent = None

        return {
            "symbol": symbol,
            "price": price,
            "change": change,
            "change_percent": change_percent,
            "signal": {
                "signal": signal["signal"],
                "confidence": int(signal["confidence"]),
                # FIX: these are None during HOLD now (no active
                # trade to show levels for) - float(None) would
                # crash, so pass None straight through instead.
                "entry": (
                    float(signal["entry"])
                    if signal["entry"] is not None else None
                ),
                "stoploss": (
                    float(signal["stoploss"])
                    if signal["stoploss"] is not None else None
                ),
                "target1": (
                    float(signal["target1"])
                    if signal["target1"] is not None else None
                ),
                "target2": (
                    float(signal["target2"])
                    if signal["target2"] is not None else None
                ),
                "reasons": signal["reasons"]
            },
            "trend": trend
        }

    async def get_quote(self, symbol="^NSEI"):

        return await self.api.last_price(symbol)

    async def get_candles(self, symbol="^NSEI", interval=None):

        # Falls back to the default (5m) for anything not in our
        # supported list, rather than passing something invalid
        # straight through to Yahoo.
        interval = interval if interval in SUPPORTED_INTERVALS else DEFAULT_INTERVAL

        range_ = SUPPORTED_INTERVALS[interval]

        data = await self.api.chart(symbol, interval=interval, range_=range_)

        result = data["chart"]["result"][0]

        timestamps = result["timestamp"]
        meta = result["meta"]

        from datetime import datetime

        quote = result["indicators"]["quote"][0]

        # FIX: this was two SEPARATE bugs that compounded on larger
        # timeframes (15m/30m/1h), causing candles to render as one
        # giant stretched blob:
        #   1. Timestamp was a separate raw array, not tied to the
        #      DataFrame. After dropna() removed some rows, df.iloc[i]
        #      no longer lined up with timestamps[i] AT ALL - candles
        #      were being plotted against the wrong times entirely.
        #   2. dropna() (no subset) dropped a row if ANY column was
        #      null, including Volume - which Yahoo sometimes returns
        #      as null (not 0) on higher timeframes, silently
        #      discarding rows with perfectly valid price data.
        # Building the df WITH Timestamp as a real column keeps
        # everything moving together through dropna/reset_index, and
        # restricting dropna to price columns stops Volume nulls from
        # wiping out valid candles.
        df = pd.DataFrame({
            "Timestamp": timestamps,
            "Open": quote["open"],
            "High": quote["high"],
            "Low": quote["low"],
            "Close": quote["close"],
            "Volume": quote["volume"]
        })

        df = df.dropna(subset=["Open", "High", "Low", "Close"])
        df = df.reset_index(drop=True)

        # Volume specifically can still be null (see above) even
        # though we no longer drop the row for it - treat those as 0
        # rather than leaving NaN to break downstream volume math.
        df["Volume"] = df["Volume"].fillna(0)

        latest_date = datetime.fromtimestamp(
            df.iloc[-1]["Timestamp"]
        ).date()

        df = Indicators.add_all(df)

        # FIX: previous_close now comes from Yahoo's own meta field
        # (actual previous trading session close), not the first
        # candle of the fetched range which was wrong whenever
        # range_ > 1 day. Falls back to the first candle's close
        # only if Yahoo's meta doesn't include either field at all,
        # so a missing key never crashes the endpoint.
        prev_close_raw = (
            meta.get("previousClose")
            or meta.get("chartPreviousClose")
        )

        if prev_close_raw is None:
            previous_close = float(df.iloc[0]["Close"])
        else:
            previous_close = float(prev_close_raw)

        today_high = -999999
        today_low = 999999
        today_start_index = 0

        candles = []

        def _safe(val):
            return None if pd.isna(val) else float(val)

        # FIX: NIFTY the index has no real traded volume - Yahoo
        # always reports 0 for it (confirmed on Angel One's side
        # too, straight from their own support forum: indices
        # aren't directly traded). When Angel One is configured, we
        # overlay real volume from NIFTY's nearest-expiry futures
        # contract instead, matched to each candle by timestamp.
        volume_map = {}

        if AngelClient.is_configured():
            try:
                loop = asyncio.get_event_loop()
                volume_map = await loop.run_in_executor(
                    self._executor,
                    self._angel_market.get_futures_volume_map
                )
            except Exception as e:
                print(f"[market] Angel One futures volume fetch failed: {e}")

        for i in range(len(df)):

            row_timestamp = int(df.iloc[i]["Timestamp"])

            candle_date = datetime.fromtimestamp(row_timestamp).date()

            if candle_date == latest_date:

                # FIX: track the first candle belonging to today
                # using this same date comparison already proven
                # correct for today_high/today_low - the frontend
                # now uses this directly (today_start_index) instead
                # of re-deriving "today" from JS Date/timezone
                # parsing, which was occasionally off by one candle
                # and pulled in part of the previous session.
                if today_high == -999999:
                    today_start_index = i

                today_high = max(
                    today_high,
                    float(df.iloc[i]["High"])
                )

                today_low = min(
                    today_low,
                    float(df.iloc[i]["Low"])
                )

            candles.append({

                # FIX: shifted by IST_OFFSET_SECONDS so the chart
                # library (which displays timestamps as-is, treating
                # them as UTC) shows correct Indian market-hours
                # times instead of raw UTC.
                "time": row_timestamp + IST_OFFSET_SECONDS,
                "open": float(df.iloc[i]["Open"]),
                "high": float(df.iloc[i]["High"]),
                "low": float(df.iloc[i]["Low"]),
                "close": float(df.iloc[i]["Close"]),
                "volume": volume_map.get(
                    row_timestamp, int(df.iloc[i]["Volume"])
                ),
                "ema20": _safe(df.iloc[i]["EMA20"]),
                "ema50": _safe(df.iloc[i]["EMA50"]),
                "ema200": _safe(df.iloc[i]["EMA200"])

            })

        # FIX: this used to be df.iloc[0]["Open"] - the open of the
        # very FIRST candle in the whole fetched range (which can
        # span multiple days, or years for weekly/monthly
        # timeframes), not today's actual opening candle. Now uses
        # today_start_index (found in the loop above), so it's
        # today's real open regardless of how much history was
        # fetched alongside it.
        today_open = (
            float(df.iloc[today_start_index]["Open"])
            if today_high != -999999
            else float(df.iloc[0]["Open"])
        )

        return {

            "candles": candles,
            "today_open": today_open,
            "today_high": today_high,
            "today_low": today_low,
            "today_start_index": today_start_index,
            "previous_close": previous_close

        }
