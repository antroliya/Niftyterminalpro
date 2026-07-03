async function loadData() {

    try {

        const response = await fetch("/api/signal");

        const data = await response.json();

        document.getElementById("price").innerText =
            data.price.toFixed(2);

        document.getElementById("signal").innerText =
            data.signal.signal;

        document.getElementById("confidence").innerText =
            data.signal.confidence + " %";

        document.getElementById("entry").innerText =
            data.signal.entry.toFixed(2);

        document.getElementById("sl").innerText =
            data.signal.stoploss.toFixed(2);

        document.getElementById("t1").innerText =
            data.signal.target1.toFixed(2);

        document.getElementById("t2").innerText =
            data.signal.target2.toFixed(2);

        const signal = document.getElementById("signal");

        signal.className = "";

        if (data.signal.signal.includes("BUY")) {
            signal.classList.add("buy");
        } else {
            signal.classList.add("sell");
        }

        document.getElementById("updated").innerText =
            new Date().toLocaleTimeString();

    } catch (err) {

        console.log(err);

    }

}

loadData();

setInterval(loadData, 5000);