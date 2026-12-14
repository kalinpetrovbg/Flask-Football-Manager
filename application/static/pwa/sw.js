"use strict";
// Only the public offline notice is cached. Never cache authenticated HTML,
// API responses, match timelines, form submissions or credentials.
const CACHE = "pythonmanager-offline-v1";
const OFFLINE = "/offline.html";
self.addEventListener("install", event => {
    event.waitUntil(caches.open(CACHE).then(cache => cache.add(OFFLINE)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", event => {
    event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key.startsWith("pythonmanager-offline-") && key !== CACHE).map(key => caches.delete(key)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", event => {
    if (event.request.method !== "GET" || event.request.mode !== "navigate" || new URL(event.request.url).origin !== self.location.origin) return;
    event.respondWith(fetch(event.request, {cache:"no-store"}).catch(async () => (await caches.match(OFFLINE)) || new Response("PythonManager requires an internet connection.", {status:503,headers:{"Content-Type":"text/plain; charset=utf-8"}})));
});
