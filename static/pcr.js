// ==========================
// PCR / OPTION CHAIN / MAX PAIN PANEL
// ==========================
//
// This data changes slowly (backend caches it for 30s and it's
// scraped via a real browser), so we poll it far less often than
// price/candles.

function pcrSentimentLabel(pcr) {

    // Common retail-trading heuristic, not a hard rule:
    // low PCR (more calls than puts) = bullish tilt,
    // high PCR (more puts than calls) = bearish tilt.
    if (pcr === null || pcr === undefined) {
        return "--";
    }

    if (pcr < 0.7) {
        return "Bullish";
    }

    if (pcr > 1.3) {
        return "Bearish";
    }

    return "Neutral";
}

// Formats a raw OI number (contract count) into Indian
// Crore/Lakh notation, e.g. 12500000 -> "1.25 Cr", 845000 -> "8.45 L"
function formatIndianOI(value) {

    if (value === null || value === undefined) {
        return "--";
    }

    const abs = Math.abs(value);
    const sign = value < 0 ? "-" : "";

    if (abs >= 1e7) {
        return sign + (abs / 1e7).toFixed(2) + " Cr";
    }

    if (abs >= 1e5) {
        return sign + (abs / 1e5).toFixed(2) + " L";
    }

    return sign + abs.toLocaleString("en-IN");
}

function formatChange(value) {

    if (value === null || value === undefined) {
        return "--";
    }

    const sign = value >= 0 ? "+" : "";

    return sign + formatIndianOI(value);
}

function updatePCRGauge(pcr) {

    const needle = document.getElementById("pcrNeedle");

    if (!needle) return;

    // Map pcr (clamped 0 to 2) onto -90deg (far left / low PCR)
    // through +90deg (far right / high PCR). 1.0 sits dead center.
    const clamped = Math.max(0, Math.min(2, pcr === null ? 1 : pcr));

    const angle = -90 + (clamped / 2) * 180;

    needle.setAttribute("transform", `rotate(${angle} 100 100)`);
}

async function loadPCR() {

    try {

        const res = await fetch("/api/pcr");
        const data = await res.json();

        if (data.status === "error") {
            console.log("PCR Error:", data.message);
            return;
        }

        // ===== Option Chain (Total) card =====

        const ocCallOI = document.getElementById("ocCallOI");
        const ocPutOI = document.getElementById("ocPutOI");
        const ocCallChange = document.getElementById("ocCallChange");
        const ocPutChange = document.getElementById("ocPutChange");

        if (ocCallOI) ocCallOI.innerText = formatIndianOI(data.total_call_oi);
        if (ocPutOI) ocPutOI.innerText = formatIndianOI(data.total_put_oi);

        if (ocCallChange) {
            ocCallChange.innerText = formatChange(data.total_call_change_oi);
        }
        if (ocPutChange) {
            ocPutChange.innerText = formatChange(data.total_put_change_oi);
        }

        // ===== PCR Gauge card =====

        const pcrValueBig = document.getElementById("pcrValueBig");
        const pcrSentiment = document.getElementById("pcrSentiment");
        const pcrSource = document.getElementById("pcrSource");

        if (pcrValueBig) {
            pcrValueBig.innerText =
                data.pcr !== null ? data.pcr.toFixed(2) : "--";
        }

        if (pcrSource) {
            pcrSource.innerText =
                data.pcr_source === "angel_one"
                    ? "via Angel One"
                    : data.pcr_source === "nse"
                        ? "via NSE"
                        : "";
        }

        updatePCRGauge(data.pcr);

        if (pcrSentiment) {

            const label = pcrSentimentLabel(data.pcr);

            pcrSentiment.innerText = label;
            pcrSentiment.className = "";

            if (label === "Bullish") {
                pcrSentiment.classList.add("buy");
            }
            else if (label === "Bearish") {
                pcrSentiment.classList.add("sell");
            }
            else if (label === "Neutral") {
                pcrSentiment.classList.add("hold");
            }
        }

        // ===== Max Pain card =====

        const maxPainValue = document.getElementById("maxPainValue");

        if (maxPainValue) {
            maxPainValue.innerText =
                data.max_pain !== null ? data.max_pain : "--";
        }

    } catch (err) {
        console.log("PCR Fetch Error:", err);
    }
}

// FIRST LOAD (slight delay so it doesn't compete with the initial
// price/chart calls on page load)
setTimeout(loadPCR, 1000);

// AUTO REFRESH - slower than price polling since PCR data and the
// backend cache both only update every ~30s.
setInterval(loadPCR, 15000);
