// Keeps the pages, and the files that run programs after their first use, for times without a connection.
'use strict';
const PAGES = 'pages-{{version}}';
const RUNTIME = '{{runtime}}';  // The name changes with the content, so its files never change
const FILES = {{pages}};

self.addEventListener('install', event => {
  event.waitUntil(caches.open(PAGES).then(cache => cache.addAll(FILES)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', event => {
  // Other projects can share the origin, so only the caches of this site are removed
  const isOld = name => /^(pages|runtime)-[0-9a-f]{12}$/.test(name) && name !== PAGES && name !== RUNTIME;
  event.waitUntil(caches.keys().then(names => Promise.all(names.filter(isOld).map(name => caches.delete(name))))
    .then(() => self.clients.claim()));
});

async function getRuntime(request) {
  const cache = await caches.open(RUNTIME);
  const known = await cache.match(request);
  if (known) return known;
  const response = await fetch(request);
  if (response.ok) await cache.put(request, response.clone());
  return response;
}

async function getPage(request) {
  try {
    return await fetch(request);
  } catch (error) {
    const cache = await caches.open(PAGES);
    const isStart = request.url.split(/[?#]/)[0] === self.registration.scope;
    return await cache.match(isStart ? 'index.html' : request, {ignoreSearch: true}) || Promise.reject(error);
  }
}

self.addEventListener('fetch', event => {
  const {url, method} = event.request;
  if (method !== 'GET' || !url.startsWith(self.registration.scope)) return;
  event.respondWith(url.startsWith(`${self.registration.scope}${RUNTIME}/`) ? getRuntime(event.request) : getPage(event.request));
});
