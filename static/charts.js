const chart = LightweightCharts.createChart(
    document.getElementById("chart"),
    {
        width: document.getElementById("chart").clientWidth,
        // FIX: was hardcoded to 700 while the CSS container was
        // 500px, clipping off the bottom ~200px - exactly where
        // the volume histogram and time axis both render. Reading
        // clientHeight keeps this permanently in sync with the CSS.
        height: document.getElementById("chart").clientHeight,

        layout: {
            background: { color: "#111827" },
            textColor: "#d1d5db"
        },

        grid: {
            vertLines: { color: "#2d3748" },
            horzLines: { color: "#2d3748" }
        },

        rightPriceScale: {
            borderColor: "#4b5563",
            // FIX: tighter margins give the candles more of the
            // chart's vertical space to work with (less empty
            // padding above/below), which makes the library's
            // auto-selected tick increments finer since it has more
            // room to fit more gridlines without labels overlapping.
            // Note: lightweight-charts always picks its own "nice"
            // round numbers for tick spacing (e.g. 10/20/50) based
            // on available space - there's no option to force an
            // exact fixed step, but this gets it much closer.
            scaleMargins: {
                top: 0.08,
                bottom: 0.28
            }
        },

        timeScale: {
            borderColor: "#4b5563",
            // FIX: without these, intraday (5m) candles didn't
            // show time-of-day labels on the x-axis at all.
            timeVisible: true,
            secondsVisible: false
        }
    }
);

// ==========================
// SERIES
// ==========================

const candles = chart.addCandlestickSeries();

const volume = chart.addHistogramSeries({
    priceFormat: { type: "volume" },
    priceScaleId: ""
});

volume.priceScale().applyOptions({
    scaleMargins: { top: 0.82, bottom: 0 }
});

const ema20 = chart.addLineSeries({ color: "#00ff99", lineWidth: 2 });
const ema50 = chart.addLineSeries({ color: "#ff9800", lineWidth: 2 });
const ema200 = chart.addLineSeries({ color: "#ff1744", lineWidth: 2 });

// Price lines storage

// Price lines storage

let livePriceLine = null;

let priceLines = [];

let dayHighLine = null;

let dayLowLine = null;

// Only zoom to the initial tight range once - after that, refreshes
// shouldn't fight with whatever the person has manually zoomed/
// panned to. Reset to true whenever the timeframe changes, so the
// new dataset gets its own fresh initial zoom.
let isFirstChartLoad = true;

// Which timeframe button is currently selected - drives the
// interval query param on /api/candles.
let currentInterval = "5m";

// ==========================
// LOAD CHART DATA
// ==========================

async function loadChart() {

    try {

        const response = await fetch(`/api/candles?interval=${currentInterval}`);
        const data = await response.json();

        // FIX: clear the "Chart Loading..." placeholder text now
        // that we actually have data to render. It was never
        // removed before, so it sat visible behind the canvas.
        const chartContainer = document.getElementById("chart");
        if (chartContainer && chartContainer.firstChild && chartContainer.firstChild.nodeType === Node.TEXT_NODE) {
            chartContainer.removeChild(chartContainer.firstChild);
        }

        candles.setData(data.candles);

        window.candleData = data.candles;
        window.todayHigh = data.today_high;
        window.todayLow = data.today_low;

        // FIX: the "Market Levels" panel existed in index.html but
        // nothing ever wrote values into it - it always showed the
        // placeholder "0.00". This data was already being fetched
        // here, just never used.
        const mOpen = document.getElementById("mOpen");
        const mHigh = document.getElementById("mHigh");
        const mLow = document.getElementById("mLow");
        const mPrev = document.getElementById("mPrev");

        if (mOpen) mOpen.innerText = data.today_open.toFixed(2);
        if (mHigh) mHigh.innerText = data.today_high.toFixed(2);
        if (mLow) mLow.innerText = data.today_low.toFixed(2);
        if (mPrev) mPrev.innerText = data.previous_close.toFixed(2);

        volume.setData(
            data.candles.map(c => ({
                time: c.time,
                value: c.volume,
                color: c.close >= c.open ? "#22c55e" : "#ef4444"
            }))
        );

        // FIX: EMA20/50/200 can be null for the earliest candles
        // (not enough bars yet for the rolling window). Sending
        // null straight to setData caused the library to draw a
        // stray diagonal line connecting to a fallback point.
        // We filter those points out entirely instead.
        ema20.setData(
            data.candles
                .filter(c => c.ema20 !== null)
                .map(c => ({ time: c.time, value: c.ema20 }))
        );
        ema50.setData(
            data.candles
                .filter(c => c.ema50 !== null)
                .map(c => ({ time: c.time, value: c.ema50 }))
        );
        ema200.setData(
            data.candles
                .filter(c => c.ema200 !== null)
                .map(c => ({ time: c.time, value: c.ema200 }))
        );

        // FIX: this used to draw its own BUY/SELL arrows from a
        // simple EMA20/EMA50 crossover - completely independent of
        // the actual SignalEngine (which also weighs PCR, OI,
        // volume, VWAP, patterns, MTF, ADX, VIX, time-of-day, and a
        // persistence filter). The two could legitimately disagree,
        // which looked like a bug ("chart says BUY, history doesn't
        // show it"). Markers now come from the real signal history
        // instead, so what's on the chart always matches the
        // sidebar exactly.
        try {

            const historyRes = await fetch("/api/signal-history");
            const historyData = await historyRes.json();

            // History is newest-first; sort oldest-first to walk
            // through chronologically for the dedup step below.
            const sortedHistory = (historyData.history || [])
                .filter(h => h.timestamp)
                .sort((a, b) => a.timestamp - b.timestamp);

            // FIX: was creating a marker (with a text label) for
            // EVERY history entry, including back-to-back SELL ->
            // STRONG SELL -> SELL flickers within the same overall
            // direction - the chart became an unreadable wall of
            // overlapping "SELL"/"STRONG SELL" text. Two changes:
            //   1. Dropped the text label entirely - just a colored
            //      arrow now, full detail is one hover/click away in
            //      the Signal History sidebar.
            //   2. Only mark genuine DIRECTION changes (BUY-family
            //      <-> SELL-family), not every confidence-tier
            //      flicker within the same direction.
            const markers = [];
            let lastDirection = null;

            for (const h of sortedHistory) {

                const isBuy = h.signal.includes("BUY");
                const direction = isBuy ? "BUY" : "SELL";

                if (direction === lastDirection) {
                    continue;
                }

                lastDirection = direction;

                markers.push({
                    time: h.timestamp,
                    position: isBuy ? "belowBar" : "aboveBar",
                    color: isBuy ? "#22c55e" : "#ef4444",
                    shape: isBuy ? "arrowUp" : "arrowDown"
                });
            }

            candles.setMarkers(markers);

        } catch (err) {
            console.log("Signal history markers error:", err);
        }

        // FIX: by default the chart auto-scales its price axis to
        // fit ALL loaded data, which spans a wide enough range that
        // the y-axis shows coarse increments. Zooming to just
        // TODAY's candles on first load makes the price axis
        // auto-fit a much tighter, more useful range. Uses
        // today_start_index from the backend (same date-comparison
        // logic already proven correct for today_high/today_low).
        // Only makes sense for intraday intervals though - for
        // 1D/1W/1M candles "today" is just the single most recent
        // bar, so show the full fetched range instead.
        if (isFirstChartLoad && data.candles.length > 0) {

            const isIntraday = currentInterval.endsWith("m");

            if (isIntraday) {
                chart.timeScale().setVisibleLogicalRange({
                    from: data.today_start_index || 0,
                    to: data.candles.length - 1
                });
            }
            else {
                chart.timeScale().fitContent();
            }

            isFirstChartLoad = false;
        }

    } catch (err) {
        console.log("Chart Error:", err);
    }
}

// ==========================
// LOAD SIGNALS + LINES
// ==========================

async function loadSignals() {

    try {

        const res = await fetch("/api/signal");
        const data = await res.json();

        const levels = data.signal;

        if (!levels) return;

        // Remove old price lines safely
        if (priceLines.length > 0) {
            priceLines.forEach(line => {
                try {
                    candles.removePriceLine(line);
                } catch (e) {}
            });
        }

        priceLines = [];

        // FIX: entry/SL/target1/target2 are null during HOLD now (no
        // active trade) - createPriceLine({price: null}) would draw
        // garbage/crash. Only draw these lines when there's an
        // actual trade to show.
        if (levels.entry !== null) {

            // ENTRY
            priceLines.push(candles.createPriceLine({
                price: levels.entry,
                color: "#facc15",
                lineWidth: 2,
                lineStyle: 0,
                axisLabelVisible: true,
                title: "ENTRY"
            }));

            // SL
            priceLines.push(candles.createPriceLine({
                price: levels.stoploss,
                color: "#ef4444",
                lineWidth: 2,
                lineStyle: 2,
                axisLabelVisible: true,
                title: "SL"
            }));

            // T1
            priceLines.push(candles.createPriceLine({
                price: levels.target1,
                color: "#22c55e",
                lineWidth: 2,
                lineStyle: 0,
                axisLabelVisible: true,
                title: "T1"
            }));

            // T2
            priceLines.push(candles.createPriceLine({
                price: levels.target2,
                color: "#3b82f6",
                lineWidth: 2,
                lineStyle: 0,
                axisLabelVisible: true,
                title: "T2"
            }));
        }
		

// ==========================
// LIVE PRICE LINE
// ==========================

// Remove previous live line

if (livePriceLine) {
    candles.removePriceLine(livePriceLine);
}

let liveColor = "#facc15";

// FIX: levels.entry is null during HOLD now - guard the comparison
// so it doesn't throw, just falls back to the neutral yellow color.
if (levels.entry !== null) {

    if (data.price > levels.entry) {
        liveColor = "#22c55e";
    }
    else if (data.price < levels.entry) {
        liveColor = "#ef4444";
    }
}

livePriceLine = candles.createPriceLine({

    price: data.price,

    color: liveColor,

    lineWidth: 3,

    lineStyle: 0,

    axisLabelVisible: true,

    title: `LIVE ${data.price.toFixed(2)}`

});

// ==========================
// DAY HIGH / DAY LOW
// ==========================

if (dayHighLine) {
    candles.removePriceLine(dayHighLine);
}

if (dayLowLine) {
    candles.removePriceLine(dayLowLine);
}

const dayHigh = window.todayHigh;
const dayLow = window.todayLow;

dayHighLine = candles.createPriceLine({
    price: dayHigh,
    color: "#22c55e",
    lineWidth: 2,
    lineStyle: 2,
    axisLabelVisible: true,
    title: "DAY HIGH"
});

dayLowLine = candles.createPriceLine({
    price: dayLow,
    color: "#ef4444",
    lineWidth: 2,
    lineStyle: 2,
    axisLabelVisible: true,
    title: "DAY LOW"
});

// ==========================
// (signalBox panel removed - it duplicated the same
// Signal/Confidence/Entry/SL/T1/T2 already shown in the top card
// row, just as a separate floating box)
// ==========================

    } catch (err) {
        console.log("Signal Error:", err);
    }
}

// ==========================
// TIMEFRAME SELECTOR
// ==========================

document.querySelectorAll(".tf-btn").forEach(btn => {

    btn.addEventListener("click", () => {

        const interval = btn.dataset.interval;

        if (interval === currentInterval) return;

        currentInterval = interval;

        document.querySelectorAll(".tf-btn").forEach(b => {
            b.classList.remove("tf-active");
        });

        btn.classList.add("tf-active");

        // Switching timeframe means a completely different dataset
        // (different interval AND range) - it needs its own fresh
        // initial zoom, not whatever range was visible before.
        isFirstChartLoad = true;

        loadChart();
    });
});

// ==========================
// INIT
// ==========================

loadChart();
loadSignals();

// AUTO REFRESH
setInterval(() => {
    loadChart();
    loadSignals();
}, 5000);

// RESIZE
window.addEventListener("resize", () => {
    const container = document.getElementById("chart");
    chart.applyOptions({
        width: container.clientWidth,
        height: container.clientHeight
    });
});