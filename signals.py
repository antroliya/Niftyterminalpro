"""
=========================================
NiftyTerminal Pro v3
signals.py

Signal scoring, layered:

  1. Price action (EMA/RSI/MACD) - the
     original core signal
  2. PCR / OI confirmation
  3. Volume confirmation
  4. VWAP confirmation
  5. Candlestick pattern
  6. Multi-timeframe (15m) agreement
  7. ADX trend-strength modifier
  8. India VIX caution
  9. Time-of-day caution
 10. Persistence/whipsaw filter (final
     signal must repeat before it "sticks")

Every layer beyond #1 is OPTIONAL - if the
data for it isn't available (PCR not
fetched yet, VIX fetch failed, etc.) that
layer is just skipped rather than guessed
or blocking signal generation.
=========================================
"""

import pandas as pd


class SignalEngine:

    # Raw signal must repeat this many consecutive checks before
    # it's actually shown - prevents a single noisy candle from
    # flipping the displayed signal back and forth (whipsaw).
    PERSISTENCE_REQUIRED = 2

    # Volatile session windows (IST) where trend-following signals
    # are less reliable (opening-range chop, closing squaring-off).
    VOLATILE_WINDOWS = [
        (9, 15, 9, 30),    # market open
        (15, 15, 15, 30),  # market close
    ]

    def __init__(self):
        self._pending_signal = None
        self._pending_count = 0
        self._confirmed_signal = None

        # FIX: entry/stoploss/targets used to recompute from the
        # live price on EVERY call, so they kept drifting every 5s
        # even while the displayed signal itself stayed on HOLD -
        # looked like the trade levels were randomly changing. Now
        # frozen to whatever they were when the CURRENT confirmed
        # signal was set, and only refreshed when that signal
        # actually changes to a new one.
        self._frozen_signal = None
        self._frozen_entry = None
        self._frozen_stoploss = None
        self._frozen_target1 = None
        self._frozen_target2 = None
        self._frozen_confidence = None

        # FIX: Entry/SL/Target1/Target2 used to be recalculated from
        # the live price on EVERY call, so they visibly drifted every
        # 5s even while the displayed signal itself was still stable
        # (e.g. "HOLD" the whole time). Now frozen to the values at
        # the moment a signal is actually confirmed/changes, and only
        # refreshed when the confirmed signal itself changes -
        # confidence % and reasons still update live since those are
        # meant to reflect current conviction, not the trade setup.
        self._frozen_signal = None
        self._frozen_entry = None
        self._frozen_stoploss = None
        self._frozen_target1 = None
        self._frozen_target2 = None

    # ==========================
    # CANDLESTICK PATTERNS
    # ==========================

    @staticmethod
    def _detect_candle_pattern(df):
        """
        Looks at the last two candles for a few classic patterns.
        Returns (pattern_name, bullish) where bullish is True/False,
        or None for indecision patterns like Doji. Returns None if
        no recognizable pattern.
        """

        if len(df) < 2:
            return None

        prev = df.iloc[-2]
        curr = df.iloc[-1]

        curr_body = abs(curr["Close"] - curr["Open"])

        # Bullish Engulfing
        if (
            prev["Close"] < prev["Open"]
            and curr["Close"] > curr["Open"]
            and curr["Close"] >= prev["Open"]
            and curr["Open"] <= prev["Close"]
        ):
            return ("Bullish Engulfing", True)

        # Bearish Engulfing
        if (
            prev["Close"] > prev["Open"]
            and curr["Close"] < curr["Open"]
            and curr["Open"] >= prev["Close"]
            and curr["Close"] <= prev["Open"]
        ):
            return ("Bearish Engulfing", False)

        total_range = curr["High"] - curr["Low"]

        if total_range <= 0:
            return None

        lower_wick = min(curr["Open"], curr["Close"]) - curr["Low"]
        upper_wick = curr["High"] - max(curr["Open"], curr["Close"])

        # Hammer (bullish reversal) - long lower wick, small body
        # near the top of the range.
        if lower_wick > 2 * curr_body and upper_wick < curr_body:
            return ("Hammer", True)

        # Shooting Star (bearish reversal) - long upper wick, small
        # body near the bottom of the range.
        if upper_wick > 2 * curr_body and lower_wick < curr_body:
            return ("Shooting Star", False)

        # Doji (indecision) - body is tiny relative to the range.
        # Not directional on its own.
        if curr_body < 0.1 * total_range:
            return ("Doji", None)

        return None

    # ==========================
    # TIME-OF-DAY
    # ==========================

    def _is_volatile_window(self, ist_hour, ist_minute):

        minutes = ist_hour * 60 + ist_minute

        for h1, m1, h2, m2 in self.VOLATILE_WINDOWS:

            start = h1 * 60 + m1
            end = h2 * 60 + m2

            if start <= minutes <= end:
                return True

        return False

    # ==========================
    # MAIN SIGNAL
    # ==========================

    def generate(self, df, pcr_data=None, context=None):
        """
        pcr_data (optional): PCREngine.get_pcr()'s cached dict.
        context (optional): {"mtf_trend", "vix_level", "ist_hour",
            "ist_minute"} from MarketEngine. Both default to None
        so this still works standalone (e.g. tests) - those
        confirmation layers are simply skipped, not guessed.
        """

        context = context or {}

        row = df.iloc[-1]

        score = 0
        reasons = []

        # ----- 1. Price action -----
        #
        # FIX: EMA/MACD used to only ADD points when bullish, never
        # SUBTRACT when bearish - meaning "SELL" mostly meant "not
        # enough bullish evidence" rather than genuine bearish
        # confirmation. Made symmetric so a real downtrend actively
        # scores as bearish, same as an uptrend actively scores as
        # bullish - should make both BUY and SELL more meaningful
        # (fewer signals from what's really just "nothing going on").

        if row["EMA20"] > row["EMA50"]:
            score += 25
            reasons.append("EMA20 > EMA50")

        elif row["EMA20"] < row["EMA50"]:
            score -= 25
            reasons.append("EMA20 < EMA50 (Bearish)")

        if row["EMA50"] > row["EMA200"]:
            score += 25
            reasons.append("EMA50 > EMA200")

        elif row["EMA50"] < row["EMA200"]:
            score -= 25
            reasons.append("EMA50 < EMA200 (Bearish)")

        if 50 <= row["RSI"] <= 70:
            score += 20
            reasons.append("RSI Bullish")

        elif 30 <= row["RSI"] < 50:
            score -= 20
            reasons.append("RSI Bearish")

        if row["RSI"] > 70:
            score -= 10
            reasons.append("RSI Overbought")

        elif row["RSI"] < 30:
            score += 10
            reasons.append("RSI Oversold")

        if row["MACD"] > row["MACD_SIGNAL"]:
            score += 30
            reasons.append("MACD Bullish")

        elif row["MACD"] < row["MACD_SIGNAL"]:
            score -= 30
            reasons.append("MACD Bearish")

        # ----- 2. PCR / OI confirmation -----

        if pcr_data is not None:

            pcr = pcr_data.get("pcr")

            if pcr is not None:

                # Same Bullish/Neutral/Bearish heuristic used
                # elsewhere on the dashboard (see pcr.js).
                if pcr < 0.7:
                    score += 15
                    reasons.append(f"PCR Bullish ({pcr})")

                elif pcr > 1.3:
                    score -= 15
                    reasons.append(f"PCR Bearish ({pcr})")

            call_change = pcr_data.get("total_call_change_oi")
            put_change = pcr_data.get("total_put_change_oi")

            if call_change is not None and put_change is not None:

                if put_change > call_change:
                    score += 10
                    reasons.append("Put OI Buildup")

                elif call_change > put_change:
                    score -= 10
                    reasons.append("Call OI Buildup")

        # ----- 3. Volume confirmation -----
        #
        # High volume alongside an already-bullish/bearish setup
        # suggests real participation behind the move, not noise.

        vol_avg = row.get("VOL_AVG20")

        if vol_avg is not None and not pd.isna(vol_avg) and vol_avg > 0:

            vol_ratio = row["Volume"] / vol_avg

            if vol_ratio > 1.5:

                if score > 0:
                    score += 10
                    reasons.append(f"Volume Confirms ({vol_ratio:.1f}x avg)")

                elif score < 0:
                    score -= 10
                    reasons.append(f"Volume Confirms ({vol_ratio:.1f}x avg)")

        # ----- 4. VWAP confirmation -----

        vwap = row.get("VWAP")

        if vwap is not None and not pd.isna(vwap):

            if row["Close"] > vwap:
                score += 10
                reasons.append("Price > VWAP")

            elif row["Close"] < vwap:
                score -= 10
                reasons.append("Price < VWAP")

        # ----- 5. Candlestick pattern -----

        pattern = self._detect_candle_pattern(df)

        if pattern is not None:

            name, bullish = pattern

            if bullish is True:
                score += 10
                reasons.append(f"{name} Pattern")

            elif bullish is False:
                score -= 10
                reasons.append(f"{name} Pattern")

            else:
                reasons.append(f"{name} (Indecision)")

        # ----- 6. Multi-timeframe (15m) agreement -----

        mtf_trend = context.get("mtf_trend")

        if mtf_trend == "BULLISH":
            score += 15
            reasons.append("15m Trend Agrees")

        elif mtf_trend == "BEARISH":
            score -= 15
            reasons.append("15m Trend Agrees")

        # ----- 7. ADX trend-strength modifier -----
        #
        # Applied as a modifier on everything accumulated so far,
        # not as its own independent vote - ADX says nothing about
        # DIRECTION, only whether the market is trending enough for
        # the above signals to be trustworthy.

        adx = row.get("ADX")

        if adx is not None and not pd.isna(adx):

            if adx > 25 and score != 0:
                # Real trend underway - modest conviction boost in
                # whichever direction the score already leans.
                score += 15 if score > 0 else -15
                reasons.append(f"Strong Trend (ADX {adx:.0f})")

            elif adx < 15:
                # Choppy/sideways market - trend-following signals
                # produce more false positives here, so dampen
                # overall conviction rather than trusting it fully.
                score = int(score * 0.6)
                reasons.append(f"Choppy Market (ADX {adx:.0f})")

        # ----- 8. India VIX caution -----
        #
        # FIX: this used to always do score -= 10 regardless of
        # sign - which correctly dampened a bullish score (50 -> 40)
        # but made a bearish score WORSE, not dampened (-50 -> -60,
        # the opposite of "be cautious here"). High VIX means
        # uncertain markets in general, so it should pull conviction
        # toward zero in EITHER direction, not add bearish
        # conviction for free.

        vix_level = context.get("vix_level")

        if vix_level is not None and vix_level > 20:

            if score > 0:
                score -= 10
            elif score < 0:
                score += 10

            reasons.append(f"High VIX Caution ({vix_level})")

        # ----- 9. Time-of-day caution -----
        #
        # FIX: same direction bug as VIX above - dampens toward zero
        # now instead of always subtracting.

        ist_hour = context.get("ist_hour")
        ist_minute = context.get("ist_minute")

        if (
            ist_hour is not None
            and ist_minute is not None
            and self._is_volatile_window(ist_hour, ist_minute)
        ):
            if score > 0:
                score -= 15
            elif score < 0:
                score += 15

            reasons.append("Volatile Session Window")

        # ----- Classification -----
        #
        # Thresholds scaled proportionally from the original
        # 80/60/40 (out of a max 100 with just price action) so
        # "STRONG BUY" means the same thing whether or not every
        # confirmation layer happened to have data available. Max
        # possible score with everything aligned bullish: 100
        # (price action) + 25 (PCR/OI) + 10 (volume) + 10 (VWAP)
        # + 10 (pattern) + 15 (MTF) + 15 (ADX boost) = 185.
        #
        # FIX: added a symmetric STRONG SELL tier, now that price
        # action scoring is fully bidirectional (see #1 above) - a
        # score of -160 and -75 both used to just say "SELL" with no
        # way to tell a strong bearish setup from a marginal one,
        # same issue STRONG BUY already solved on the bullish side.
        if score >= 148:
            raw_signal = "STRONG BUY"

        elif score >= 111:
            raw_signal = "BUY"

        elif score > -111:
            raw_signal = "HOLD"

        elif score > -148:
            raw_signal = "SELL"

        else:
            raw_signal = "STRONG SELL"

        # ----- 10. Persistence / whipsaw filter -----
        #
        # The raw signal above must repeat for PERSISTENCE_REQUIRED
        # consecutive checks before it's actually shown.

        if raw_signal == self._pending_signal:
            self._pending_count += 1
        else:
            self._pending_signal = raw_signal
            self._pending_count = 1

        if (
            self._confirmed_signal is None
            or self._pending_count >= self.PERSISTENCE_REQUIRED
        ):
            self._confirmed_signal = raw_signal

        final_signal = self._confirmed_signal

        if final_signal != raw_signal:
            reasons.append(f"(Raw: {raw_signal}, confirming...)")

        entry = round(row["Close"], 2)
        atr = round(row["ATR"], 2)

        # FIX: stoploss/targets used to ALWAYS be stoploss=below,
        # target=above, regardless of whether the signal was BUY or
        # SELL. For a SELL/STRONG SELL, that's backwards - a short
        # position profits when price falls, so its target should be
        # BELOW entry and its stoploss ABOVE. This is why SELL
        # signals showed a negative "Reward" in the Risk/Reward
        # panel (entry - target came out negative when target was
        # above entry). Now direction-aware.
        # FIX: SL/Target were 1x/2x/3x ATR - too tight for 5-min NIFTY
        # noise, causing trades to get stopped out by normal
        # volatility even when the directional call was right (0/7
        # win rate in early tracking, all losses attributed
        # non-specifically since there were no wins yet to contrast
        # against). Widened to 2x/4x/6x ATR - same 1:2/1:3 R:R
        # ratios, just more room to breathe before invalidating the
        # trade.
        if final_signal in ("SELL", "STRONG SELL"):
            stoploss = round(entry + (atr * 2), 2)
            target1 = round(entry - (atr * 4), 2)
            target2 = round(entry - (atr * 6), 2)
        else:
            stoploss = round(entry - (atr * 2), 2)
            target1 = round(entry + (atr * 4), 2)
            target2 = round(entry + (atr * 6), 2)

        # FIX: was max(0, score) - which meant any bearish (negative)
        # score showed confidence near 0%, no matter how strongly
        # bearish it actually was (a score of -30 and -125 both
        # showed "0%"). Confidence should reflect CONVICTION
        # strength regardless of direction - a strong SELL deserves
        # a meaningfully higher % than a weak/borderline one, same
        # as a strong BUY does.
        MAX_POSSIBLE_SCORE = 185
        confidence_percent = round(
            abs(score) / MAX_POSSIBLE_SCORE * 100
        )

        # FIX: freeze entry/SL/targets/confidence to the moment the
        # signal actually changes, instead of recalculating from live
        # price/score on every single call. Two problems this fixes:
        #   1. The Risk/Reward panel was visibly jittering every 5s
        #      even while still showing "HOLD" the whole time.
        #   2. Confidence was updating live independently of the
        #      signal label (which lags behind on purpose, via the
        #      persistence filter) - producing nonsense combinations
        #      like "STRONG SELL 49%" when the confirmed label was a
        #      few cycles old but confidence reflected right-now's
        #      score, which had since drifted well below the "STRONG"
        #      threshold's minimum 80%.
        # FIX: HOLD isn't a tradeable signal - showing Entry/SL/
        # Target during HOLD looked like an active trade
        # recommendation when there wasn't one (and defaulted to
        # BUY-style direction regardless of what the market was
        # actually doing, which was actively misleading). Only
        # BUY/STRONG BUY/SELL/STRONG SELL get real trade levels now;
        # HOLD returns None for all of them.
        if final_signal != self._frozen_signal:

            self._frozen_signal = final_signal
            self._frozen_confidence = min(100, confidence_percent)

            if final_signal == "HOLD":
                self._frozen_entry = None
                self._frozen_stoploss = None
                self._frozen_target1 = None
                self._frozen_target2 = None
            else:
                self._frozen_entry = entry
                self._frozen_stoploss = stoploss
                self._frozen_target1 = target1
                self._frozen_target2 = target2

        return {
            "signal": final_signal,
            "confidence": self._frozen_confidence,
            "entry": self._frozen_entry,
            "stoploss": self._frozen_stoploss,
            "target1": self._frozen_target1,
            "target2": self._frozen_target2,
            "reasons": reasons
        }

    @staticmethod
    def compute_trend(df):
        """
        Derives an overall market trend label purely from EMA
        structure + price position - no extra data source needed.
        Distinct from the BUY/SELL/HOLD signal above: this reflects
        the broader trend context, not a trade recommendation.
        """

        row = df.iloc[-1]

        ema20 = row["EMA20"]
        ema50 = row["EMA50"]
        ema200 = row["EMA200"]
        close = row["Close"]

        if ema20 > ema50 > ema200 and close > ema20:
            return {"trend": "BULLISH", "label": "Uptrend"}

        if ema20 < ema50 < ema200 and close < ema20:
            return {"trend": "BEARISH", "label": "Downtrend"}

        return {"trend": "NEUTRAL", "label": "Sideways"}
