let lastSignal = "";

let signalHistory = [];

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
// SIGNAL HISTORY
// ==========================

function updateHistory(signal) {

    const now = new Date().toLocaleTimeString();

    let cls = "history-hold";

    if (signal.includes("BUY")) {

        cls = "history-buy";

    }
    else if (signal.includes("SELL")) {

        cls = "history-sell";

    }

    signalHistory.unshift(
        `<div>
            <span class="history-time">${now}</span>
            <span class="${cls}">${signal}</span>
        </div>`
    );

    // Keep only last 20 signals
    if (signalHistory.length > 20) {

        signalHistory.pop();

    }

    document.getElementById("historyBox").innerHTML =
        signalHistory.join("");

}

// ==========================
// RISK / REWARD
// ==========================

function updateRiskReward(signal) {

    const entry = signal.entry;
    const sl = signal.stoploss;
    const target = signal.target1;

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

        // SIGNAL
        document.getElementById("signal").innerText =
            data.signal.signal;

        // CONFIDENCE
        document.getElementById("confidence").innerText =
            data.signal.confidence + " %";

        // ENTRY
        document.getElementById("entry").innerText =
            data.signal.entry.toFixed(2);

        // STOP LOSS
        document.getElementById("sl").innerText =
            data.signal.stoploss.toFixed(2);

        // TARGET 1
        document.getElementById("t1").innerText =
            data.signal.target1.toFixed(2);

        // TARGET 2
        document.getElementById("t2").innerText =
            data.signal.target2.toFixed(2);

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

    updateHistory(
        data.signal.signal
    );
	
}

lastSignal = data.signal.signal;

if (signalHistory.length === 0) {

    updateHistory(data.signal.signal);

}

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

// AUTO REFRESH
setInterval(loadData, 5000);