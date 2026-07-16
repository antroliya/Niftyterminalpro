"""
=========================================
NiftyTerminal Pro v3
pcr_worker.py

Standalone worker script that fetches NSE
option-chain data via Playwright's ASYNC
API, run in its own separate OS process.

WHY A SEPARATE PROCESS:
app.py needs asyncio's SelectorEventLoop on
Windows (aiohttp's HTTPS client to Yahoo
breaks under the default ProactorEventLoop).
Playwright needs the opposite - it launches
the browser as a subprocess, which asyncio's
SelectorEventLoop does NOT support on
Windows (raises NotImplementedError). These
two requirements directly conflict inside a
single process.

Running Playwright here, in its own process
with Python's untouched default event loop
policy (ProactorEventLoop), sidesteps the
conflict entirely - pcr.py calls this script
via subprocess.run() rather than importing
Playwright directly.

WHY ASYNC API (not sync_api):
Playwright's sync API depends on the
`greenlet` package's compiled C extension.
On very new Python versions (e.g. 3.14),
greenlet may not yet have a prebuilt wheel
available, so its install can silently end
up broken (ModuleNotFoundError: greenlet._greenlet).
The async API has no such dependency, so
using it here avoids that entirely.

Usage:  python pcr_worker.py <symbol>
Output: JSON to stdout on success.
        "ERROR: <message>" to stderr and a
        non-zero exit code on failure.
=========================================
"""

import sys
import json
import asyncio

from playwright.async_api import async_playwright

NSE_BASE_URL = "https://www.nseindia.com"
NSE_OPTION_CHAIN_PAGE = f"{NSE_BASE_URL}/option-chain"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/138.0 Safari/537.36"
)


async def fetch(symbol):

    async with async_playwright() as p:

        # FIX: some networks (often antivirus/firewall software doing
        # HTTPS inspection) break HTTP/2 negotiation with certain
        # sites, causing ERR_HTTP2_PROTOCOL_ERROR. Forcing HTTP/1.1
        # via this flag works around it.
        browser = await p.chromium.launch(
            headless=True,
            args=["--disable-http2"]
        )

        context = await browser.new_context(user_agent=USER_AGENT)

        page = await context.new_page()

        # FIX: "domcontentloaded" waits for the ENTIRE page (ads,
        # trackers, analytics scripts) to finish - if any one of
        # those hangs, the whole navigation times out even though
        # NSE's own content arrived fine. "commit" only waits for
        # the connection to be established and the response to
        # start, which is all we actually need before grabbing
        # cookies. Retries once more before giving up, since NSE's
        # response time can be inconsistent.
        last_error = None

        for attempt in range(2):

            try:
                await page.goto(
                    NSE_BASE_URL, wait_until="commit", timeout=30000
                )
                await page.wait_for_timeout(2000)

                await page.goto(
                    NSE_OPTION_CHAIN_PAGE,
                    wait_until="commit",
                    timeout=30000
                )
                await page.wait_for_timeout(2000)

                last_error = None
                break

            except Exception as e:
                last_error = e

        if last_error is not None:
            raise last_error

        await page.close()

        url = (
            f"{NSE_BASE_URL}/api/option-chain-indices"
            f"?symbol={symbol}"
        )

        response = await context.request.get(
            url,
            headers={
                "Accept": "application/json",
                "Referer": NSE_OPTION_CHAIN_PAGE
            }
        )

        if not response.ok:
            raise RuntimeError(
                f"NSE option-chain API returned status "
                f"{response.status}"
            )

        data = await response.json()

        await browser.close()

        return data


if __name__ == "__main__":

    symbol = sys.argv[1] if len(sys.argv) > 1 else "NIFTY"

    try:
        result = asyncio.run(fetch(symbol))
        print(json.dumps(result))

    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
