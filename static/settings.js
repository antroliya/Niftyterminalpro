// ==========================
// ANGEL ONE SETTINGS MODAL
// ==========================

async function checkAngelStatus() {

    const statusBox = document.getElementById("settingsStatus");

    if (!statusBox) return;

    try {

        const res = await fetch("/api/angel-credentials/status");
        const data = await res.json();

        if (data.configured) {
            statusBox.textContent = "✅ Connected to Angel One";
            statusBox.className = "settings-status connected";
        }
        else {
            statusBox.textContent =
                "Not connected - add your details below";
            statusBox.className = "settings-status not-connected";
        }

    } catch (err) {
        console.log("Angel status check error:", err);
    }
}

function openSettingsModal() {

    const modal = document.getElementById("settingsModal");

    if (!modal) return;

    modal.classList.add("open");

    checkAngelStatus();
}

function closeSettingsModal() {

    const modal = document.getElementById("settingsModal");

    if (!modal) return;

    modal.classList.remove("open");

    const msg = document.getElementById("settingsMessage");
    if (msg) {
        msg.textContent = "";
        msg.className = "";
    }
}

async function saveAngelCredentials() {

    const apiKey = document.getElementById("angelApiKey").value.trim();
    const clientCode = document.getElementById("angelClientCode").value.trim();
    const mpin = document.getElementById("angelMpin").value.trim();
    const totpSecret = document.getElementById("angelTotpSecret").value.trim();

    const msg = document.getElementById("settingsMessage");

    if (!apiKey || !clientCode || !mpin || !totpSecret) {
        if (msg) {
            msg.textContent = "Please fill in all four fields.";
            msg.className = "error";
        }
        return;
    }

    try {

        const res = await fetch("/api/angel-credentials", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                api_key: apiKey,
                client_code: clientCode,
                mpin: mpin,
                totp_secret: totpSecret
            })
        });

        const data = await res.json();

        if (data.status === "ok") {

            if (msg) {
                msg.textContent = "Saved! It'll be used on the next PCR refresh.";
                msg.className = "success";
            }

            // Clear the sensitive fields from the form now that
            // they're saved server-side.
            document.getElementById("angelApiKey").value = "";
            document.getElementById("angelClientCode").value = "";
            document.getElementById("angelMpin").value = "";
            document.getElementById("angelTotpSecret").value = "";

            checkAngelStatus();

        }
        else {
            if (msg) {
                msg.textContent = data.message || "Something went wrong.";
                msg.className = "error";
            }
        }

    } catch (err) {
        if (msg) {
            msg.textContent = "Could not reach the server.";
            msg.className = "error";
        }
        console.log("Angel save error:", err);
    }
}

// ==========================
// WIRING
// ==========================

const settingsBtn = document.getElementById("settingsBtn");
const settingsCancel = document.getElementById("settingsCancel");
const settingsSave = document.getElementById("settingsSave");
const settingsModal = document.getElementById("settingsModal");

if (settingsBtn) {
    settingsBtn.addEventListener("click", openSettingsModal);
}

if (settingsCancel) {
    settingsCancel.addEventListener("click", closeSettingsModal);
}

if (settingsSave) {
    settingsSave.addEventListener("click", saveAngelCredentials);
}

// Click outside the modal box to close it too.
if (settingsModal) {
    settingsModal.addEventListener("click", (e) => {
        if (e.target === settingsModal) {
            closeSettingsModal();
        }
    });
}
