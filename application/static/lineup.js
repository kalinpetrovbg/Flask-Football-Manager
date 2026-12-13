"use strict";
(() => {
    const form = document.getElementById("lineup-selection");
    if (!form) return;
    const groups = [...form.querySelectorAll("[data-required]")];
    const target = Number(form.dataset.benchTarget);
    const formation = document.getElementById("formation");
    const tactic = document.getElementById("tactic");
    const autoSelect = document.getElementById("auto-select-lineup");
    const apply = document.getElementById("apply-lineup-settings");
    const tacticNote = document.getElementById("tactic-note");
    function syncSettings(rebalance = false) {
        const required = JSON.parse(formation.selectedOptions[0].dataset.requirements);
        for (const group of groups) {
            group.dataset.required = String(required[group.dataset.position]);
        }
        if (rebalance) adjustStarters();
        // Submit the settings currently shown in the editor.
        form.querySelector('input[name="formation"]').value = formation.value;
        form.querySelector('input[name="tactic"]').value = tactic.value;
        tacticNote.textContent = tactic.selectedOptions[0].dataset.note;
        const url = new URL(autoSelect.href);
        url.searchParams.set("formation", formation.value);
        url.searchParams.set("tactic", tactic.value);
        autoSelect.href = url.href;
        update();
    }
    function adjustStarters() {
        // Groups are rendered in descending position rating order.
        const rows = [...form.querySelectorAll("[data-player]")];
        const starter = row => row.querySelector('input[name="starter"]');
        const reserve = row => row.querySelector('input[name="reserve"]');
        const previousBench = new Set(rows.filter(row => reserve(row).checked));
        const previousStarters = new Set(rows.filter(row => starter(row).checked));
        for (const group of groups) {
            const candidates = [...group.querySelectorAll("[data-player]")];
            const selected = candidates.filter(row => starter(row).checked);
            const others = candidates.filter(row => !starter(row).checked);
            const chosen = new Set([...selected, ...others].slice(0, Number(group.dataset.required)));
            for (const row of candidates) starter(row).checked = chosen.has(row);
        }
        // Keep existing reserves where possible, then add displaced starters.
        const remaining = rows.filter(row => !starter(row).checked);
        const bench = new Set([
            ...remaining.filter(row => previousBench.has(row)),
            ...remaining.filter(row => !previousBench.has(row) && previousStarters.has(row)),
            ...remaining.filter(row => !previousBench.has(row) && !previousStarters.has(row))
        ].slice(0, target));
        for (const row of rows) reserve(row).checked = bench.has(row);
    }
    const count = name => form.querySelectorAll('input[name="' + name + '"]:checked').length;
    function update() {
        let valid = true;
        for (const group of groups) {
            const n = group.querySelectorAll('input[name="starter"]:checked').length;
            const required = Number(group.dataset.required);
            group.querySelector(".pm-position-count").textContent = n + "/" + required + " starters";
            group.classList.toggle("pm-lineup-invalid", n !== required);
            valid = valid && n === required;
        }
        const starters = count("starter"), reserves = count("reserve");
        valid = valid && starters === 11 && reserves === target;
        document.getElementById("lineup-count").textContent = starters + "/11 starters · " + reserves + "/" + target + " reserves";
        document.getElementById("lineup-warning").hidden = valid;
        const chosen = [...form.querySelectorAll("[data-player]")].filter(row => row.querySelector('input[name="starter"]').checked);
        for (const stat of document.querySelectorAll("[data-scouting]")) {
            const rating = chosen.length ? Math.round(chosen.reduce((sum,row) => sum + Number(row.dataset[stat.dataset.scouting]),0)/chosen.length) : 0;
            const away = Number(stat.dataset.awayRating);
            stat.querySelector("[data-scout-home]").textContent = rating;
            stat.querySelector("[data-scout-bar]").style.width = (rating+away ? 100*rating/(rating+away) : 50) + "%";
        }
        for (const button of form.querySelectorAll('button[type="submit"]')) button.disabled = !valid;
    }
    form.addEventListener("change", event => {
        const input = event.target;
        if (input.name !== "starter" && input.name !== "reserve") return;
        const row = input.closest("[data-player]");
        const other = row.querySelector('input[name="' + (input.name === "starter" ? "reserve" : "starter") + '"]');
        if (input.checked) other.checked = false;
        // A normal 18-player squad automatically uses all non-starters as reserves.
        if (form.querySelectorAll("[data-player]").length === 18 && target === 7) {
            for (const row of form.querySelectorAll("[data-player]")) {
                row.querySelector('input[name="reserve"]').checked = !row.querySelector('input[name="starter"]').checked;
            }
        }
        update();
    });
    formation.addEventListener("change", () => syncSettings(true));
    tactic.addEventListener("change", () => syncSettings());
    syncSettings();
    // Without JavaScript the original GET form still works.
    apply.hidden = true;
})();
