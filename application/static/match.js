"use strict";
(() => {
    const root = document.getElementById("match-centre");
    if (!root) return;
    const byId = id => document.getElementById(id);
    const list = byId("match-events");
    let eventCount = list.children.length;
    function render(state) {
        byId("match-minute").textContent = state.minute + "′";
        byId("match-status").textContent = state.finished ? "Full-time" : (state.minute === 45 ? "Half-time" : "Live match");
        byId("match-score").textContent = state.score.join(" : ");
        byId("match-progress").value = state.minute;
        byId("match-replay").hidden = !state.finished;
        for (const event of state.events.slice(eventCount)) {
            const row = document.createElement("li");
            row.dataset.kind = event.kind;
            const minute = document.createElement("time");
            minute.textContent = event.minute + "′";
            const text = document.createElement("span");
            text.textContent = event.text;
            row.append(minute, text);
            list.prepend(row);
        }
        eventCount = state.events.length;
        for (const element of document.querySelectorAll("[data-stat]")) {
            const key = element.dataset.stat;
            const [home, away] = state.stats[key];
            const suffix = key === "possession" ? "%" : "";
            element.querySelector("[data-home]").textContent = home + suffix;
            element.querySelector("[data-away]").textContent = away + suffix;
            element.querySelector("[data-bar]").style.width = (home + away ? home * 100 / (home + away) : 50) + "%";
        }
    }
    async function poll() {
        const started = performance.now();
        let finished = false;
        try {
            const response = await fetch(root.dataset.stateUrl, {cache: "no-store", credentials: "same-origin", signal: AbortSignal.timeout(5000)});
            if (!response.ok || response.redirected) throw new Error("Match unavailable");
            const state = await response.json();
            render(state);
            finished = state.finished;
            byId("match-connection").hidden = true;
        } catch {
            byId("match-connection").hidden = false;
        }
        if (!finished) setTimeout(poll, Math.max(100, 1000 - (performance.now() - started)));
    }
    poll();
})();
