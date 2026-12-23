
// Keeps the site for use without a connection. Browsers only allow this on https and on the own computer.
if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});
