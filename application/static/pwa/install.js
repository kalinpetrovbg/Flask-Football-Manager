"use strict";
(() => {
    if ("serviceWorker" in navigator && window.isSecureContext) {
        navigator.serviceWorker.register("/sw.js", {scope:"/"}).catch(() => {});
    }
    const button = document.getElementById("install-app");
    if (!button) return;
    let prompt;
    window.addEventListener("beforeinstallprompt", event => {
        event.preventDefault();
        prompt = event;
        button.hidden = false;
    });
    button.addEventListener("click", async () => {
        if (!prompt) return;
        const current = prompt;
        prompt = undefined;
        button.hidden = true;
        await current.prompt();
    });
    window.addEventListener("appinstalled", () => { prompt = undefined; button.hidden = true; });
})();
