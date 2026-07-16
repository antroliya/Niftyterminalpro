"""
=========================================
NiftyTerminal Pro v3
indicators.py
=========================================
"""

import pandas as pd
import numpy as np


class Indicators:

    @staticmethod
    def ema(df, period):
        return df["Close"].ewm(span=period, adjust=False).mean()

    @staticmethod
    def rsi(df, period=14):

        delta = df["Close"].diff()

        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)

        avg_gain = gain.rolling(period).mean()
        avg_loss = loss.rolling(period).mean()

        # FIX: avg_loss can be 0 (pure uptrend over the window),
        # which used to produce rs = inf -> NaN/garbage RSI.
        # When avg_loss == 0: RSI = 100 if there was any gain,
        # else 50 (flat/no movement at all).
        rsi = pd.Series(index=df.index, dtype="float64")

        safe_mask = avg_loss != 0
        rsi[safe_mask] = 100 - (
            100 / (1 + (avg_gain[safe_mask] / avg_loss[safe_mask]))
        )

        zero_loss_mask = (avg_loss == 0) & (avg_gain > 0)
        rsi[zero_loss_mask] = 100

        flat_mask = (avg_loss == 0) & (avg_gain == 0)
        rsi[flat_mask] = 50

        return rsi

    @staticmethod
    def macd(df):

        ema12 = df["Close"].ewm(span=12, adjust=False).mean()
        ema26 = df["Close"].ewm(span=26, adjust=False).mean()

        macd = ema12 - ema26
        signal = macd.ewm(span=9, adjust=False).mean()

        return macd, signal

    @staticmethod
    def atr(df, period=14):

        high_low = df["High"] - df["Low"]
        high_close = abs(df["High"] - df["Close"].shift())
        low_close = abs(df["Low"] - df["Close"].shift())

        tr = pd.concat(
            [high_low, high_close, low_close],
            axis=1
        ).max(axis=1)

        return tr.rolling(period).mean()

    @staticmethod
    def vwap(df):

        tp = (
            df["High"] +
            df["Low"] +
            df["Close"]
        ) / 3

        pv = tp * df["Volume"]

        return pv.cumsum() / df["Volume"].cumsum()

    @staticmethod
    def adx(df, period=14):
        """
        Average Directional Index - measures TREND STRENGTH (not
        direction). Standard use: ADX > 25 means a real trend is
        underway (trend-following signals like EMA/MACD are more
        trustworthy); ADX < 20 means the market is choppy/sideways
        (those same signals produce more false positives).
        """

        high = df["High"]
        low = df["Low"]
        close = df["Close"]

        up_move = high.diff()
        down_move = -low.diff()

        plus_dm = pd.Series(0.0, index=df.index)
        minus_dm = pd.Series(0.0, index=df.index)

        plus_mask = (up_move > down_move) & (up_move > 0)
        minus_mask = (down_move > up_move) & (down_move > 0)

        plus_dm[plus_mask] = up_move[plus_mask]
        minus_dm[minus_mask] = down_move[minus_mask]

        tr1 = high - low
        tr2 = (high - close.shift()).abs()
        tr3 = (low - close.shift()).abs()

        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

        # Wilder's smoothing (equivalent to an EWM with alpha=1/period)
        atr = tr.ewm(alpha=1 / period, adjust=False).mean()

        plus_di = 100 * (
            plus_dm.ewm(alpha=1 / period, adjust=False).mean() / atr
        )
        minus_di = 100 * (
            minus_dm.ewm(alpha=1 / period, adjust=False).mean() / atr
        )

        di_sum = plus_di + minus_di

        # Avoid division by zero when there's genuinely no directional
        # movement at all (extremely flat price action).
        dx = pd.Series(0.0, index=df.index)
        nonzero = di_sum != 0
        dx[nonzero] = (
            100 * (plus_di[nonzero] - minus_di[nonzero]).abs()
            / di_sum[nonzero]
        )

        return dx.ewm(alpha=1 / period, adjust=False).mean()

    @staticmethod
    def add_all(df):

        df = df.copy()

        df["EMA20"] = Indicators.ema(df, 20)
        df["EMA50"] = Indicators.ema(df, 50)
        df["EMA200"] = Indicators.ema(df, 200)

        df["RSI"] = Indicators.rsi(df)

        macd, signal = Indicators.macd(df)

        df["MACD"] = macd
        df["MACD_SIGNAL"] = signal

        df["ATR"] = Indicators.atr(df)

        df["VWAP"] = Indicators.vwap(df)

        df["ADX"] = Indicators.adx(df)

        # 20-period rolling average volume, for the volume
        # confirmation check in signals.py (current volume vs
        # "normal" recent volume).
        df["VOL_AVG20"] = df["Volume"].rolling(20).mean()

        return df