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
    function syncSettings() {
        const required = JSON.parse(formation.selectedOptions[0].dataset.requirements);
        for (const group of groups) {
            group.dataset.required = String(required[group.dataset.position]);
        }
        // Keep the user's existing selections, but submit the NEW settings.
        form.querySelector('input[name="formation"]').value = formation.value;
        form.querySelector('input[name="tactic"]').value = tactic.value;
        tacticNote.textContent = tactic.selectedOptions[0].dataset.note;
        const url = new URL(autoSelect.href);
        url.searchParams.set("formation", formation.value);
        url.searchParams.set("tactic", tactic.value);
        autoSelect.href = url.href;
        update();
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
    formation.addEventListener("change", syncSettings);
    tactic.addEventListener("change", syncSettings);
    syncSettings();
    // Without JavaScript the original GET form still works.
    apply.hidden = true;
})();
