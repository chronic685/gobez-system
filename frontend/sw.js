// Gobez Systems service worker — makes the app installable and keeps the
// app shell (the page itself) working on a weak or dropped connection,
// per the System Design Plan's "works on an intermittent connection"
// requirement. API data is always fetched fresh when possible; only the
// last-seen copy is used as a fallback when the network fails.

// Bumped to v2 so devices that cached the old index.html pick up the new
// signup form (the shell is cache-first, so an unchanged name would never refresh).
const SHELL_CACHE = "gobez-shell-v2";
const DATA_CACHE = "gobez-data-v1";

const SHELL_FILES = [
  "/",
  "/manifest.json",
  "/icons/icon-192.png",
  "/icons/icon-512.png",
];

const API_PREFIXES = [
  "/courses/", "/chapters/", "/quizzes/", "/students/",
  "/facilitator/", "/parents/", "/certificates/", "/assignments/",
  "/schools", // public school list for the signup picker: must not go stale
];

// Authenticated management APIs: never serve these from a cache. Left to the
// shell's cache-first path they'd show stale lists after every create/enroll.
const BYPASS_PREFIXES = ["/admin/", "/school-admin/", "/auth/"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE).then((cache) => cache.addAll(SHELL_FILES))
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((k) => k !== SHELL_CACHE && k !== DATA_CACHE)
          .map((k) => caches.delete(k))
      )
    )
  );
  self.clients.claim();
});

function isApiGet(request) {
  if (request.method !== "GET") return false;
  const path = new URL(request.url).pathname;
  return API_PREFIXES.some((p) => path.startsWith(p));
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return; // never intercept writes (submit/grade)
  const reqPath = new URL(request.url).pathname;
  if (BYPASS_PREFIXES.some((p) => reqPath.startsWith(p))) return; // straight to network

  if (isApiGet(request)) {
    // Network-first: always prefer live data, fall back to the last
    // successful response when offline.
    event.respondWith(
      fetch(request)
        .then((response) => {
          const copy = response.clone();
          caches.open(DATA_CACHE).then((cache) => cache.put(request, copy));
          return response;
        })
        .catch(() => caches.match(request))
    );
    return;
  }

  // App shell: cache-first so the page itself still loads offline.
  event.respondWith(
    caches.match(request).then(
      (cached) =>
        cached ||
        fetch(request).then((response) => {
          const copy = response.clone();
          caches.open(SHELL_CACHE).then((cache) => cache.put(request, copy));
          return response;
        })
    )
  );
});
