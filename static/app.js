let lastSignal = "";

// ==========================
// PLAY SOUND
// ==========================
function playAlert(signal) {

    try {

        const AudioContextClass =
            window.AudioContext || window.webkitAudioContext;

        const audio = new AudioContextClass();

        const osc = audio.createOscillator();
        const gain = audio.createGain();

        osc.connect(gain);
        gain.connect(audio.destination);

        if (signal.includes("BUY")) {

            osc.frequency.value = 900;

        }
        else if (signal.includes("SELL")) {

            osc.frequency.value = 450;

        }
        else {

            osc.frequency.value = 650;

        }

        osc.type = "sine";

        gain.gain.setValueAtTime(
            0.20,
            audio.currentTime
        );

        gain.gain.exponentialRampToValueAtTime(
            0.001,
            audio.currentTime + 0.25
        );

        osc.start();
        osc.stop(audio.currentTime + 0.25);

    }
    catch (e) {

        console.log(e);

    }

}

// ==========================
// SHOW NOTIFICATION
// ==========================
function showNotification(oldSignal, newSignal) {

    const box = document.getElementById("notification");

    if (!box) return;

    box.className = "";

    if (newSignal.includes("BUY")) {
        box.classList.add("buy");
    }
    else if (newSignal.includes("SELL")) {
        box.classList.add("sell");
    }
    else {
        box.classList.add("hold");
    }

    box.innerHTML = `
        <strong>📢 Signal Changed</strong><br><br>
        Previous : ${oldSignal}<br>
        Current : <b>${newSignal}</b><br>
        Time : ${new Date().toLocaleTimeString()}
    `;

    box.style.display = "block";

    setTimeout(() => {
        box.style.display = "none";
    }, 4000);

}

// ==========================
// SIGNAL HISTORY (server-persisted)
// ==========================
//
// The server records signal changes on its own timer (see
// signal_history.py / app.py) so history keeps growing even if no
// browser tab is open. This just renders whatever the server has.

function renderHistory(entries) {

    const box = document.getElementById("historyBox");

    if (!box) return;

    if (!entries || entries.length === 0) {
        box.innerHTML = "No Signal Yet...";
        return;
    }

    box.innerHTML = entries.map(e => {

        let cls = "history-hold";

        if (e.signal.includes("BUY")) {
            cls = "history-buy";
        }
        else if (e.signal.includes("SELL")) {
            cls = "history-sell";
        }

        // Older entries saved before this feature won't have
        // confidence/entry - show them without those extras.
        const extras = [];

        if (e.confidence !== undefined && e.confidence !== null) {
            extras.push(`${e.confidence}%`);
        }

        if (e.entry !== undefined && e.entry !== null) {
            extras.push(`@ ${e.entry}`);
        }

        const extrasHtml = extras.length
            ? ` <span class="history-extra">${extras.join(" ")}</span>`
            : "";

        // FIX: reasons weren't stored/shown at all before - when a
        // signal turned out wrong there was no way to see which
        // confirmation layers actually fired at the time. Shown as
        // a hover tooltip to avoid cluttering the compact history
        // list; older entries saved before this feature won't have
        // any (empty title, harmless).
        const reasonsTitle = (e.reasons && e.reasons.length)
            ? e.reasons.join(", ")
            : "";

        return `<div title="${reasonsTitle}">
            <span class="history-time">${e.time}</span>
            <span class="${cls}">${e.signal}</span>${extrasHtml}
        </div>`;

    }).join("");

}

async function loadSignalHistory() {

    try {

        const res = await fetch("/api/signal-history");
        const data = await res.json();

        if (data.history) {
            renderHistory(data.history);
        }

    } catch (err) {
        console.log("Signal History Fetch Error:", err);
    }

}

// ==========================
// RISK / REWARD
// ==========================

function updateRiskReward(signal) {

    const entry = signal.entry;
    const sl = signal.stoploss;
    const target = signal.target1;

    // FIX: these are null during HOLD now (no active trade) -
    // null.toFixed() would crash the whole loadData() call, silently
    // breaking everything after it too. Show "--" instead.
    if (entry === null || sl === null || target === null) {

        document.getElementById("rrEntry").innerText = "--";
        document.getElementById("rrSL").innerText = "--";
        document.getElementById("rrTarget").innerText = "--";
        document.getElementById("rrRisk").innerText = "--";
        document.getElementById("rrReward").innerText = "--";
        document.getElementById("rrRatio").innerText = "--";

        return;
    }

    let risk = 0;
    let reward = 0;

    if (signal.signal.includes("SELL")) {

        risk = sl - entry;
        reward = entry - target;

    } else {

        risk = entry - sl;
        reward = target - entry;

    }

    const ratio = reward / risk;

    document.getElementById("rrEntry").innerText =
        entry.toFixed(2);

    document.getElementById("rrSL").innerText =
        sl.toFixed(2);

    document.getElementById("rrTarget").innerText =
        target.toFixed(2);

    document.getElementById("rrRisk").innerText =
        risk.toFixed(2);

    document.getElementById("rrReward").innerText =
        reward.toFixed(2);

    document.getElementById("rrRatio").innerText =
        "1 : " + ratio.toFixed(2);

}

// ==========================
// LOAD DATA
// ==========================
async function loadData() {

    try {

        const response = await fetch("/api/signal");
        const data = await response.json();

        // PRICE
        document.getElementById("price").innerText =
            data.price.toFixed(2);

        // PRICE CHANGE (+/- vs previous close)
        const priceChangeEl = document.getElementById("priceChange");

        if (priceChangeEl && data.change !== null && data.change !== undefined) {

            const sign = data.change >= 0 ? "+" : "";

            priceChangeEl.innerText =
                `${sign}${data.change.toFixed(2)} (${sign}${data.change_percent.toFixed(2)}%)`;

            priceChangeEl.className = "price-change";
            priceChangeEl.classList.add(data.change >= 0 ? "buy" : "sell");
        }

        // SIGNAL
        document.getElementById("signal").innerText =
            data.signal.signal;

        // CONFIDENCE
        document.getElementById("confidence").innerText =
            data.signal.confidence + " %";

        // FIX: entry/SL/target1/target2 are now null during HOLD
        // (no active trade to show levels for, was misleadingly
        // showing stale/default BUY-direction numbers before) -
        // .toFixed() on null would crash, so show "--" instead.

        // ENTRY
        document.getElementById("entry").innerText =
            data.signal.entry !== null ? data.signal.entry.toFixed(2) : "--";

        // STOP LOSS
        document.getElementById("sl").innerText =
            data.signal.stoploss !== null ? data.signal.stoploss.toFixed(2) : "--";

        // TARGET 1
        document.getElementById("t1").innerText =
            data.signal.target1 !== null ? data.signal.target1.toFixed(2) : "--";

        // TARGET 2
        document.getElementById("t2").innerText =
            data.signal.target2 !== null ? data.signal.target2.toFixed(2) : "--";

        // ==========================
        // MARKET TREND
        // ==========================

        const trendValue = document.getElementById("trendValue");
        const trendLabel = document.getElementById("trendLabel");

        if (trendValue && trendLabel && data.trend) {

            trendValue.innerText = data.trend.trend;
            trendLabel.innerText = data.trend.label;

            trendValue.className = "";

            if (data.trend.trend === "BULLISH") {
                trendValue.classList.add("buy");
            }
            else if (data.trend.trend === "BEARISH") {
                trendValue.classList.add("sell");
            }
            else {
                trendValue.classList.add("hold");
            }
        }

        // ==========================
        // SIGNAL COLOR
        // ==========================

        const signalElement = document.getElementById("signal");

        signalElement.className = "";

        if (data.signal.signal.includes("BUY")) {

            signalElement.classList.add("buy");

        }
        else if (data.signal.signal.includes("SELL")) {

            signalElement.classList.add("sell");

        }
        else {

            signalElement.classList.add("hold");

        }

// ==========================
// SIGNAL CHANGE NOTIFICATION
// ==========================

if (
    lastSignal !== "" &&
    lastSignal !== data.signal.signal
) {

    showNotification(
        lastSignal,
        data.signal.signal
    );

    playAlert(
        data.signal.signal
    );

    // Signal history is now recorded server-side (see
    // signal_history.py) independent of the browser, and rendered
    // via loadSignalHistory()/renderHistory() below - no need to
    // track it client-side here anymore.

}

lastSignal = data.signal.signal;

// ==========================
// RISK / REWARD
// ==========================

updateRiskReward(
    data.signal
);

        // ==========================
        // LAST UPDATED
        // ==========================

        document.getElementById("updated").innerText =
            new Date().toLocaleTimeString();

    }
    catch (err) {

        console.error(err);

    }

}

// FIRST LOAD
loadData();
loadSignalHistory();

// AUTO REFRESH
setInterval(loadData, 5000);
setInterval(loadSignalHistory, 5000);