// ===============================
// NiftyTerminal Pro v3.3
// ema.js
// ===============================

// Candlestick
const candles = chart.addCandlestickSeries();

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