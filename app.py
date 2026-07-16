import sys
import asyncio

# FIX: On Windows, the default ProactorEventLoop has long-standing
# bugs when aiohttp's HTTP client (used here to call Yahoo Finance
# over HTTPS) runs inside the same loop as the aiohttp server. It
# shows up as flaky/misleading symptoms like "coroutine was never
# awaited" warnings pointing at unrelated lines, or connections
# silently failing. Switching to SelectorEventLoop on Windows is
# the standard fix.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from aiohttp import web
import os

from config import HOST, PORT, SIGNAL_CHECK_INTERVAL_SECONDS
from market import MarketEngine
from pcr import PCREngine
from signal_history import SignalHistoryStore
from angel_client import AngelClient
from trade_tracker import TradeTracker

pcr_engine = PCREngine()
engine = MarketEngine(pcr_engine=pcr_engine)
history_store = SignalHistoryStore()
trade_tracker = TradeTracker()


async def home(request):
    return web.FileResponse(os.path.join("static", "index.html"))


async def health(request):
    return web.json_response({
        "status": "ok"
    })


async def market(request):

    try:
        data = await engine.analyse()
        return web.json_response(data)

    except Exception as e:
        return web.json_response({
            "status": "error",
            "message": str(e)
        })


async def signal(request):

    try:
        data = await engine.analyse()
        return web.json_response(data)

    except Exception as e:
        return web.json_response({
            "status": "error",
            "message": str(e)
        })


# =====================================
# TRADE LEVELS API
# =====================================

async def trade_levels(request):

    try:

        data = await engine.analyse()

        return web.json_response(data["signal"])

    except Exception as e:

        return web.json_response({
            "status": "error",
            "message": str(e)
        })


async def quote(request):

    try:
        data = await engine.get_quote()
        return web.json_response(data)

    except Exception as e:
        return web.json_response({
            "status": "error",
            "message": str(e)
        })


async def candles(request):

    try:
        interval = request.query.get("interval")
        data = await engine.get_candles(interval=interval)
        return web.json_response(data)

    except Exception as e:
        return web.json_response({
            "status": "error",
            "message": str(e)
        })


# =====================================
# PCR API (NEW)
# =====================================

async def pcr(request):

    try:
        data = await pcr_engine.get_pcr()
        return web.json_response(data)

    except Exception as e:
        return web.json_response({
            "status": "error",
            "message": str(e)
        })


async def on_shutdown(app):
    # Cleanly close the Playwright browser so it doesn't linger
    # as a zombie Chromium process after the server stops.
    await pcr_engine.close()


# =====================================
# ANGEL ONE CREDENTIALS API (NEW)
# =====================================

async def angel_credentials_status(request):
    """
    Never returns the actual credential values back to the browser -
    only whether they're configured, so the Settings panel knows
    whether to show "Connected" or the input form.
    """

    try:
        return web.json_response({
            "configured": AngelClient.is_configured()
        })

    except Exception as e:
        return web.json_response({
            "status": "error",
            "message": str(e)
        })


async def angel_credentials_save(request):

    try:
        body = await request.json()

        api_key = (body.get("api_key") or "").strip()
        client_code = (body.get("client_code") or "").strip()
        mpin = (body.get("mpin") or "").strip()
        totp_secret = (body.get("totp_secret") or "").strip()

        if not all([api_key, client_code, mpin, totp_secret]):
            return web.json_response({
                "status": "error",
                "message": "All four fields are required."
            })

        AngelClient.save_credentials(
            api_key, client_code, mpin, totp_secret
        )

        return web.json_response({"status": "ok"})

    except Exception as e:
        return web.json_response({
            "status": "error",
            "message": str(e)
        })


# =====================================
# SIGNAL HISTORY API (NEW)
# =====================================

async def signal_history_handler(request):

    try:
        entries = await history_store.get_recent()
        return web.json_response({"history": entries})

    except Exception as e:
        return web.json_response({
            "status": "error",
            "message": str(e)
        })


# =====================================
# TRADE WIN/LOSS TRACKER API (NEW)
# =====================================

async def trade_stats_handler(request):

    try:
        stats = await trade_tracker.get_stats()
        return web.json_response(stats)

    except Exception as e:
        return web.json_response({
            "status": "error",
            "message": str(e)
        })


async def trade_history_handler(request):

    try:
        trades = await trade_tracker.get_all()
        return web.json_response({"trades": trades})

    except Exception as e:
        return web.json_response({
            "status": "error",
            "message": str(e)
        })


async def _signal_watcher_loop(app):
    """
    Runs independently of any browser/request - checks the current
    signal on its own timer and records it if it changed. This is
    what makes history keep recording even with no dashboard tab
    open.
    """

    while True:

        try:
            data = await engine.analyse()

            signal_changed = await history_store.record_if_changed(
                data["signal"]["signal"],
                confidence=data["signal"]["confidence"],
                entry=data["signal"]["entry"],
                reasons=data["signal"]["reasons"]
            )

            if signal_changed:
                await trade_tracker.open_trade(
                    data["signal"]["signal"],
                    entry=data["signal"]["entry"],
                    stoploss=data["signal"]["stoploss"],
                    target1=data["signal"]["target1"],
                    confidence=data["signal"]["confidence"],
                    reasons=data["signal"]["reasons"]
                )

            # Checked every cycle (not just on signal change) since
            # price needs to be watched continuously against already-
            # open trades' target/stoploss levels.
            await trade_tracker.check_open_trades(data["price"])

        except Exception as e:
            print(f"[signal watcher] error: {e}")

        await asyncio.sleep(SIGNAL_CHECK_INTERVAL_SECONDS)


async def start_background_tasks(app):
    app["signal_watcher"] = asyncio.create_task(
        _signal_watcher_loop(app)
    )


async def stop_background_tasks(app):

    app["signal_watcher"].cancel()

    try:
        await app["signal_watcher"]

    except asyncio.CancelledError:
        pass


app = web.Application()

app.router.add_static("/static/", path="static", name="static")

app.router.add_get("/", home)
app.router.add_get("/api/health", health)
app.router.add_get("/api/market", market)
app.router.add_get("/api/signal", signal)

# TRADE LEVELS API
app.router.add_get("/api/trade-levels", trade_levels)

app.router.add_get("/api/quote", quote)
app.router.add_get("/api/candles", candles)

# PCR API
app.router.add_get("/api/pcr", pcr)

# ANGEL ONE CREDENTIALS API
app.router.add_get("/api/angel-credentials/status", angel_credentials_status)
app.router.add_post("/api/angel-credentials", angel_credentials_save)

# SIGNAL HISTORY API
app.router.add_get("/api/signal-history", signal_history_handler)

# TRADE WIN/LOSS TRACKER API
app.router.add_get("/api/trade-stats", trade_stats_handler)
app.router.add_get("/api/trade-history", trade_history_handler)

app.on_shutdown.append(on_shutdown)
app.on_startup.append(start_background_tasks)
app.on_cleanup.append(stop_background_tasks)


if __name__ == "__main__":

    web.run_app(
        app,
        host=HOST,
        port=PORT
    )
