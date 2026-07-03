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

// Candlestick Series
const candles = chart.addCandlestickSeries();

// Volume Series
const volume = chart.addHistogramSeries({
    priceFormat: {
        type: "volume"
    },
    priceScaleId: ""
});

volume.priceScale().applyOptions({
    scaleMargins: {
        top: 0.82,
        bottom: 0
    }
});

// EMA20
const ema20 = chart.addLineSeries({
    color: "#00ff99",
    lineWidth: 2,
    title: "EMA20"
});

// EMA50
const ema50 = chart.addLineSeries({
    color: "#ff9800",
    lineWidth: 2,
    title: "EMA50"
});

// EMA200
const ema200 = chart.addLineSeries({
    color: "#ff1744",
    lineWidth: 2,
    title: "EMA200"
});

async function loadChart() {

    const response = await fetch("/api/candles");

    const data = await response.json();

    // Candles
    candles.setData(data);

    // BUY / SELL Markers
    const markers = [];

    for (let i = 1; i < data.length; i++) {

        const prev = data[i - 1];
        const curr = data[i];

        // BUY Cross
        if (
            prev.ema20 <= prev.ema50 &&
            curr.ema20 > curr.ema50
        ) {
            markers.push({
                time: curr.time,
                position: "belowBar",
                color: "#22c55e",
                shape: "arrowUp",
                text: "BUY"
            });
        }

        // SELL Cross
        if (
            prev.ema20 >= prev.ema50 &&
            curr.ema20 < curr.ema50
        ) {
            markers.push({
                time: curr.time,
                position: "aboveBar",
                color: "#ef4444",
                shape: "arrowDown",
                text: "SELL"
            });
        }
    }

    // Marker Apply
    if (typeof candles.setMarkers === "function") {
        candles.setMarkers(markers);
    }

    // Volume
    volume.setData(
        data.map(c => ({
            time: c.time,
            value: c.volume,
            color: c.close >= c.open
                ? "#22c55e"
                : "#ef4444"
        }))
    );

    // EMA20
    ema20.setData(
        data.map(c => ({
            time: c.time,
            value: c.ema20
        }))
    );

    // EMA50
    ema50.setData(
        data.map(c => ({
            time: c.time,
            value: c.ema50
        }))
    );

    // EMA200
    ema200.setData(
        data.map(c => ({
            time: c.time,
            value: c.ema200
        }))
    );
}

loadChart();

setInterval(loadChart, 5000);

window.addEventListener("resize", () => {

    chart.applyOptions({
        width: document.getElementById("chart").clientWidth
    });

});