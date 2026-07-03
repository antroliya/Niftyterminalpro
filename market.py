"""
=========================================
NiftyTerminal Pro v3
market.py
=========================================
"""

import pandas as pd

from yahoo import YahooAPI
from indicators import Indicators
from signals import SignalEngine


class MarketEngine:

    def __init__(self):
        self.api = YahooAPI()

    def analyse(self, symbol="^NSEI"):

        data = self.api.chart(symbol)

        result = data["chart"]["result"][0]
        quote = result["indicators"]["quote"][0]

        df = pd.DataFrame({
            "Open": quote["open"],
            "High": quote["high"],
            "Low": quote["low"],
            "Close": quote["close"],
            "Volume": quote["volume"]
        })

        df = df.dropna().reset_index(drop=True)

        df = Indicators.add_all(df)

        signal = SignalEngine.generate(df)

        return {
            "symbol": symbol,
            "price": float(df.iloc[-1]["Close"]),
            "signal": {
                "signal": signal["signal"],
                "confidence": int(signal["confidence"]),
                "entry": float(signal["entry"]),
                "stoploss": float(signal["stoploss"]),
                "target1": float(signal["target1"]),
                "target2": float(signal["target2"]),
                "reasons": signal["reasons"]
            }
        }

    def get_quote(self, symbol="^NSEI"):

        return self.api.last_price(symbol)

    def get_candles(self, symbol="^NSEI"):

        data = self.api.chart(symbol)

        result = data["chart"]["result"][0]

        timestamps = result["timestamp"]
        quote = result["indicators"]["quote"][0]

        df = pd.DataFrame({
            "Open": quote["open"],
            "High": quote["high"],
            "Low": quote["low"],
            "Close": quote["close"],
            "Volume": quote["volume"]
        })

        df = df.dropna().reset_index(drop=True)

        df = Indicators.add_all(df)

        candles = []

        for i in range(len(df)):

            candles.append({
                "time": int(timestamps[i]),
                "open": float(df.iloc[i]["Open"]),
                "high": float(df.iloc[i]["High"]),
                "low": float(df.iloc[i]["Low"]),
                "close": float(df.iloc[i]["Close"]),
                "volume": int(df.iloc[i]["Volume"]),
                "ema20": float(df.iloc[i]["EMA20"]),
                "ema50": float(df.iloc[i]["EMA50"]),
                "ema200": float(df.iloc[i]["EMA200"])
            })

        return candles