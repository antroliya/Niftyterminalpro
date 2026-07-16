// ==========================
// TRADE WIN/LOSS PERFORMANCE
// ==========================

async function loadTradeStats() {

    try {

        const res = await fetch("/api/trade-stats");
        const stats = await res.json();

        if (stats.status === "error") {
            console.log("Trade stats error:", stats.message);
            return;
        }

        const winRateValue = document.getElementById("winRateValue");
        const winRateSub = document.getElementById("winRateSub");

        if (winRateValue) {

            if (stats.win_rate_percent === null) {
                winRateValue.innerText = "--";
                winRateValue.className = "hold";
            }
            else {
                winRateValue.innerText = stats.win_rate_percent + "%";
                winRateValue.className =
                    stats.win_rate_percent >= 50 ? "buy" : "sell";
            }
        }

        if (winRateSub) {
            winRateSub.innerText =
                stats.total_closed > 0
                    ? `${stats.wins}W / ${stats.losses}L (${stats.open} open)`
                    : "Click for details";
        }

    } catch (err) {
        console.log("Trade stats fetch error:", err);
    }
}

function renderTradePerfModal(stats) {

    const summary = document.getElementById("tradePerfSummary");
    const reasonsBox = document.getElementById("tradePerfReasons");

    if (summary) {

        summary.innerHTML = `
            <div class="trade-perf-stat">
                <span class="stat-label">Win Rate</span>
                <span class="stat-value">${stats.win_rate_percent !== null ? stats.win_rate_percent + '%' : '--'}</span>
            </div>
            <div class="trade-perf-stat">
                <span class="stat-label">Wins</span>
                <span class="stat-value" style="color:#22c55e">${stats.wins}</span>
            </div>
            <div class="trade-perf-stat">
                <span class="stat-label">Losses</span>
                <span class="stat-value" style="color:#ef4444">${stats.losses}</span>
            </div>
            <div class="trade-perf-stat">
                <span class="stat-label">Open</span>
                <span class="stat-value" style="color:#facc15">${stats.open}</span>
            </div>
        `;
    }

    if (reasonsBox) {

        if (!stats.reason_breakdown || stats.reason_breakdown.length === 0) {
            reasonsBox.innerHTML =
                '<p class="modal-sub">Not enough closed trades with the same reasons yet to say anything meaningful. Keep this running - it needs a few trades per reason before patterns are reliable.</p>';
        }
        else {
            reasonsBox.innerHTML = stats.reason_breakdown.map(r => {

                const color =
                    r.loss_rate_percent >= 60 ? "#ef4444" :
                    r.loss_rate_percent >= 40 ? "#facc15" : "#22c55e";

                return `<div class="reason-row">
                    <span class="reason-name">${r.reason}</span>
                    <span>
                        <span class="reason-loss-rate" style="color:${color}">${r.loss_rate_percent}% loss rate</span>
                        <span class="reason-samples">(${r.seen_in_wins}W / ${r.seen_in_losses}L)</span>
                    </span>
                </div>`;

            }).join("");
        }
    }
}

async function openTradePerfModal() {

    const modal = document.getElementById("tradePerfModal");

    if (!modal) return;

    modal.classList.add("open");

    try {
        const res = await fetch("/api/trade-stats");
        const stats = await res.json();
        renderTradePerfModal(stats);
    } catch (err) {
        console.log("Trade perf modal load error:", err);
    }
}

function closeTradePerfModal() {

    const modal = document.getElementById("tradePerfModal");

    if (modal) {
        modal.classList.remove("open");
    }
}

// ==========================
// WIRING
// ==========================

const tradePerfCard = document.getElementById("tradePerfCard");
const tradePerfClose = document.getElementById("tradePerfClose");
const tradePerfModal = document.getElementById("tradePerfModal");

if (tradePerfCard) {
    tradePerfCard.addEventListener("click", openTradePerfModal);
}

if (tradePerfClose) {
    tradePerfClose.addEventListener("click", closeTradePerfModal);
}

if (tradePerfModal) {
    tradePerfModal.addEventListener("click", (e) => {
        if (e.target === tradePerfModal) {
            closeTradePerfModal();
        }
    });
}

// FIRST LOAD + AUTO REFRESH (trades resolve slowly, no need to
// poll as often as price)
setTimeout(loadTradeStats, 1200);
setInterval(loadTradeStats, 20000);
