// ===============================
// NiftyTerminal Pro v3.3
// volume.js
// ===============================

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