"""
=========================================
NiftyTerminal Pro v3
yahoo.py
=========================================
"""

import aiohttp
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

    async def chart(
        self,
        symbol="^NSEI",
        interval=DEFAULT_INTERVAL,
        range_=DEFAULT_RANGE
    ):

        symbol_q = urllib.parse.quote(symbol)

        url = (
            f"{YAHOO_BASE_URL}/v8/finance/chart/"
            f"{symbol_q}"
            f"?interval={interval}"
            f"&range={range_}"
            f"&includePrePost=false"
        )

        timeout = aiohttp.ClientTimeout(total=15)

        async with aiohttp.ClientSession(
            headers=HEADERS,
            timeout=timeout
        ) as session:

            async with session.get(url) as response:

                response.raise_for_status()

                # FIX: aiohttp's response.json() strictly validates
                # the Content-Type header by default and raises
                # ContentTypeError if it isn't exactly
                # "application/json". Yahoo Finance's API doesn't
                # always send that exact header, which was silently
                # breaking every single call (both /api/signal and
                # /api/candles) right after this urllib->aiohttp
                # migration. content_type=None disables that check,
                # matching the old urllib behavior which never
                # cared about the header at all.
                return await response.json(content_type=None)

    async def last_price(self, symbol="^NSEI"):

        data = await self.chart(symbol)

        result = data["chart"]["result"][0]

        meta = result["meta"]

        return {
            "symbol": meta["symbol"],
            "price": meta["regularMarketPrice"],
            "previous_close": meta["previousClose"],
            "currency": meta["currency"],
            "exchange": meta["exchangeName"]
        }
