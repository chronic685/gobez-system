// Gobez Systems service worker — makes the app installable and keeps the
// app shell (the page itself) working on a weak or dropped connection,
// per the System Design Plan's "works on an intermittent connection"
// requirement. The page itself is cached; public course content is
// network-first with an offline fallback; personal/privileged API calls
// (progress, auth, admin, facilitator) always go straight to the network.

// Cache names are bumped whenever caching rules change. The activate handler
// deletes every cache not named here, which also purges stale per-user API
// responses (e.g. an old /me/progress) that earlier versions stored.
// v3: /me/ and /facilitator/ are now network-only (see BYPASS_PREFIXES).
// v4: new Learning Mode lesson/quiz layout in index.html (the page is cache-first,
//     so returning devices only pick up a changed index.html when this name changes).
// v5: optional lesson video embed in index.html.
// v6: curriculum rewrite -- chapters split into separate lesson/visualize/
//     real-life/video pages, per-chapter quiz pill removed, exam-only
//     assessment (no chapter quizzes). Needed again because index.html
//     changed but its own cache-first fetch can't see that on its own.
const SHELL_CACHE ="gobez-shell-v6";
const DATA_CACHE = "gobez-data-v2";

const SHELL_FILES = [
  "/",
  "/manifest.json",
  "/icons/icon-192.png",
  "/icons/icon-512.png",
];

// Public, non-personal reads: network-first, last-seen copy only as an offline fallback.
const API_PREFIXES = [
  "/courses/", "/chapters/", "/quizzes/", "/certificates/", "/assignments/",
  "/schools", // public school list for the signup picker: must not go stale
];

// Everything user-specific or privileged is network-only: the service worker
// doesn't touch these requests at all, so they never get cached or answered
// from a cache. (Previously /me/progress fell through to the cache-first shell
// path and froze at its first-ever response, so a student's progress looked
// stale after completing a quiz -- and a cached copy could outlive a logout.)
const BYPASS_PREFIXES = ["/me/", "/auth/", "/admin/", "/school-admin/", "/facilitator/", "/health"];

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
