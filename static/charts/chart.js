// ===============================
// NiftyTerminal Pro v3.3
// chart.js
// ===============================

const chart = LightweightCharts.createChart(
    document.getElementById("chart"),
    {
        width: document.getElementById("chart").clientWidth,
        height: 500,

        layout: {
            background: {
                color: "#111827"
            },
            textColor: "#d1d5db"
        },

        grid: {
            vertLines: {
                color: "#2d3748"
            },
            horzLines: {
                color: "#2d3748"
            }
        },

        rightPriceScale: {
            borderColor: "#4b5563"
        },

        timeScale: {
            borderColor: "#4b5563"
        }
    }
);

// Resize
window.addEventListener("resize", () => {

    chart.applyOptions({
        width: document.getElementById("chart").clientWidth
    });

});