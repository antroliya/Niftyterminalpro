from aiohttp import web
import os

from config import HOST, PORT
from market import MarketEngine

engine = MarketEngine()


async def home(request):
    return web.FileResponse(os.path.join("static", "index.html"))


async def health(request):
    return web.json_response({
        "status": "ok"
    })


async def market(request):

    try:
        return web.json_response(engine.analyse())

    except Exception as e:
        return web.json_response({
            "status": "error",
            "message": str(e)
        })


async def signal(request):

    try:
        return web.json_response(engine.analyse())

    except Exception as e:
        return web.json_response({
            "status": "error",
            "message": str(e)
        })


# =====================================
# TRADE LEVELS API (NEW)
# =====================================

async def trade_levels(request):

    try:

        data = engine.analyse()

        return web.json_response(data["signal"])

    except Exception as e:

        return web.json_response({
            "status": "error",
            "message": str(e)
        })


async def quote(request):

    try:
        return web.json_response(engine.get_quote())

    except Exception as e:
        return web.json_response({
            "status": "error",
            "message": str(e)
        })


async def candles(request):

    try:
        return web.json_response(engine.get_candles())

    except Exception as e:
        return web.json_response({
            "status": "error",
            "message": str(e)
        })


app = web.Application()

app.router.add_static("/static/", path="static", name="static")

app.router.add_get("/", home)
app.router.add_get("/api/health", health)
app.router.add_get("/api/market", market)
app.router.add_get("/api/signal", signal)

# NEW API
app.router.add_get("/api/trade-levels", trade_levels)

app.router.add_get("/api/quote", quote)
app.router.add_get("/api/candles", candles)


if __name__ == "__main__":

    web.run_app(
        app,
        host=HOST,
        port=PORT
    )