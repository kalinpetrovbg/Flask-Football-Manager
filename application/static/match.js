"use strict";
(() => {
    const root = document.getElementById("match-centre");
    if (!root) return;
    const byId = id => document.getElementById(id);
    const list = byId("match-events");
    let eventCount = list.children.length;
    function cardIcon(red, decorative = false) {
        const icon = document.createElement("span");
        icon.className = "pm-card-icon " + (red ? "pm-card-red" : "pm-card-yellow");
        if (decorative) icon.setAttribute("aria-hidden", "true");
        else {
            icon.setAttribute("role", "img");
            icon.setAttribute("aria-label", red ? "Red card" : "Yellow card");
            icon.title = red ? "Red card" : "Yellow card";
        }
        return icon;
    }
    function render(state) {
        byId("match-minute").textContent = state.minute + "′";
        byId("match-status").textContent = state.finished ? "Full-time" : (state.minute === 45 || state.minute === 105 ? "Half-time" : state.minute >= 90 ? "Extra time" : "Live match");
        byId("match-score").textContent = state.score.join(" : ");
        byId("match-progress").max = state.duration;
        byId("match-progress").value = state.minute;
        byId("match-end-minute").textContent = state.duration + "′";
        byId("match-penalties").hidden = !state.penalties;
        if (state.penalties) byId("match-penalties").textContent = "Penalties: " + state.penalties.join(" : ");
        byId("fitness-home").textContent = state.fitness[0] + "%";
        byId("fitness-away").textContent = state.fitness[1] + "%";
        byId("match-replay").hidden = !state.finished;
        for (const event of state.events.slice(eventCount)) {
            const row = document.createElement("li");
            row.dataset.kind = event.kind;
            const minute = document.createElement("time");
            minute.textContent = event.minute + "′";
            const text = document.createElement("span");
            if (event.kind === "card" || event.kind === "red_card") text.append(cardIcon(event.kind === "red_card", true));
            text.append(document.createTextNode(event.text));
            row.append(minute, text);
            list.prepend(row);
        }
        eventCount = state.events.length;
        byId("match-commentary-title").textContent = state.finished ? "Match report" : "Live commentary";
        for (const element of document.querySelectorAll("[data-scorers]")) {
            element.replaceChildren(...(state.scorers || []).filter(g => g.side === Number(element.dataset.scorers)).map(g => {
                const div = document.createElement("div");
                div.textContent = g.player + " " + g.minute + "′";
                return div;
            }));
        }
        if (state.finished && state.ratings && state.ratings.length) {
            byId("match-ratings").hidden = false;
            for (const table of document.querySelectorAll("[data-ratings]")) {
                table.replaceChildren(...state.ratings[Number(table.dataset.ratings)].map(p => {
                    const tr = document.createElement("tr");
                    for (const val of [p.name + " (" + p.position + ")", p.rating.toFixed(1), p.goals, p.assists, p.minutes ?? "–", p.fitness === undefined ? "–" : p.fitness + "%"]) {
                        const td = document.createElement("td");
                        td.textContent = val;
                        if (!tr.children.length) {
                            for (let i = 0; i < (p.yellow_cards || 0); i++) td.append(cardIcon(false));
                            if (p.red_cards) td.append(cardIcon(true));
                        }
                        tr.append(td);
                    }
                    return tr;
                }));
            }
        }
        for (const element of document.querySelectorAll("[data-stat]")) {
            const key = element.dataset.stat;
            const [home, away] = state.stats[key];
            const suffix = key === "possession" ? "%" : "";
            element.querySelector("[data-home]").textContent = home + suffix;
            element.querySelector("[data-away]").textContent = away + suffix;
            element.querySelector(".pm-stat-track").classList.toggle("pm-stat-empty", home + away === 0);
            element.querySelector("[data-bar]").style.width = (home + away ? home * 100 / (home + away) : 0) + "%";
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
