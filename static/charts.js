const chart = LightweightCharts.createChart(
    document.getElementById("chart"),
    {
        width: document.getElementById("chart").clientWidth,
        height: 500,

        layout: {
            background: { color: "#111827" },
            textColor: "#d1d5db"
        },

        grid: {
            vertLines: { color: "#2d3748" },
            horzLines: { color: "#2d3748" }
        },

        rightPriceScale: {
            borderColor: "#4b5563"
        },

        timeScale: {
            borderColor: "#4b5563"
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

// ==========================
// LOAD CHART DATA
// ==========================

async function loadChart() {

    try {

        const response = await fetch("/api/candles");
        const data = await response.json();

        candles.setData(data);

        window.candleData = data;

        volume.setData(
            data.map(c => ({
                time: c.time,
                value: c.volume,
                color: c.close >= c.open ? "#22c55e" : "#ef4444"
            }))
        );

        ema20.setData(data.map(c => ({ time: c.time, value: c.ema20 })));
        ema50.setData(data.map(c => ({ time: c.time, value: c.ema50 })));
        ema200.setData(data.map(c => ({ time: c.time, value: c.ema200 })));

        // BUY / SELL MARKERS
        const markers = [];

        for (let i = 1; i < data.length; i++) {

            const prev = data[i - 1];
            const curr = data[i];

            if (prev.ema20 <= prev.ema50 && curr.ema20 > curr.ema50) {
                markers.push({
                    time: curr.time,
                    position: "belowBar",
                    color: "#22c55e",
                    shape: "arrowUp",
                    text: "BUY"
                });
            }

            if (prev.ema20 >= prev.ema50 && curr.ema20 < curr.ema50) {
                markers.push({
                    time: curr.time,
                    position: "aboveBar",
                    color: "#ef4444",
                    shape: "arrowDown",
                    text: "SELL"
                });
            }
        }

        candles.setMarkers(markers);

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
		

// ==========================
// LIVE PRICE LINE
// ==========================

// Remove previous live line

if (livePriceLine) {
    candles.removePriceLine(livePriceLine);
}

let liveColor = "#facc15";

if (data.price > levels.entry) {

    liveColor = "#22c55e";

}
else if (data.price < levels.entry) {

    liveColor = "#ef4444";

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

const highs = window.candleData.map(c => c.high);
const lows = window.candleData.map(c => c.low);

const dayHigh = Math.max(...highs);
const dayLow = Math.min(...lows);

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
// SIGNAL PANEL
// ==========================


        // SIGNAL PANEL
        const panel = document.getElementById("signalBox");

        if (panel) {
            panel.innerHTML = `
                <b>Signal:</b> ${data.signal.signal}<br>
                <b>Confidence:</b> ${data.signal.confidence}%<br>
                <b>Entry:</b> ${levels.entry}<br>
                <b>SL:</b> ${levels.stoploss}<br>
                <b>T1:</b> ${levels.target1}<br>
                <b>T2:</b> ${levels.target2}
            `;
        }

    } catch (err) {
        console.log("Signal Error:", err);
    }
}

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
    chart.applyOptions({
        width: document.getElementById("chart").clientWidth
    });
});