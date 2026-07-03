"""
=========================================
NiftyTerminal Pro v3
signals.py
=========================================
"""

class SignalEngine:

    @staticmethod
    def generate(df):

        row = df.iloc[-1]

        score = 0
        reasons = []

        # EMA Trend
        if row["EMA20"] > row["EMA50"]:
            score += 25
            reasons.append("EMA20 > EMA50")

        if row["EMA50"] > row["EMA200"]:
            score += 25
            reasons.append("EMA50 > EMA200")

        # RSI
        if 50 <= row["RSI"] <= 70:
            score += 20
            reasons.append("RSI Bullish")

        elif row["RSI"] > 70:
            score -= 10
            reasons.append("RSI Overbought")

        elif row["RSI"] < 30:
            score += 10
            reasons.append("RSI Oversold")

        # MACD
        if row["MACD"] > row["MACD_SIGNAL"]:
            score += 30
            reasons.append("MACD Bullish")

        # Final Signal
        if score >= 80:
            signal = "STRONG BUY"

        elif score >= 60:
            signal = "BUY"

        elif score >= 40:
            signal = "HOLD"

        else:
            signal = "SELL"

        entry = round(row["Close"], 2)
        atr = round(row["ATR"], 2)

        stoploss = round(entry - atr, 2)

        target1 = round(entry + (atr * 2), 2)

        target2 = round(entry + (atr * 3), 2)

        return {
            "signal": signal,
            "confidence": score,
            "entry": entry,
            "stoploss": stoploss,
            "target1": target1,
            "target2": target2,
            "reasons": reasons
        }