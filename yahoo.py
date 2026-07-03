"""
=========================================
NiftyTerminal Pro v3
yahoo.py
=========================================
"""

import json
import urllib.request
import urllib.parse

from config import (
    YAHOO_BASE_URL,
    HEADERS,
    DEFAULT_INTERVAL,
    DEFAULT_RANGE
)


class YahooAPI:

    def __init__(self):
        pass

    def chart(
        self,
        symbol="^NSEI",
        interval=DEFAULT_INTERVAL,
        range_=DEFAULT_RANGE
    ):

        symbol = urllib.parse.quote(symbol)

        url = (
            f"{YAHOO_BASE_URL}/v8/finance/chart/"
            f"{symbol}"
            f"?interval={interval}"
            f"&range={range_}"
            f"&includePrePost=false"
        )

        request = urllib.request.Request(
            url,
            headers=HEADERS
        )

        with urllib.request.urlopen(request, timeout=15) as response:

            return json.loads(
                response.read().decode("utf-8")
            )

    def last_price(self, symbol="^NSEI"):

        data = self.chart(symbol)

        result = data["chart"]["result"][0]

        meta = result["meta"]

        return {
            "symbol": meta["symbol"],
            "price": meta["regularMarketPrice"],
            "previous_close": meta["previousClose"],
            "currency": meta["currency"],
            "exchange": meta["exchangeName"]
        }