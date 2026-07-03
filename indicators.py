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

        rs = avg_gain / avg_loss

        return 100 - (100 / (1 + rs))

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

        return df