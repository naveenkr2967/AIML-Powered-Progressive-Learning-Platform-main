/* AutoLearn PWA Service Worker — Versioned App Shell & Strict No-PII Caching */
const CACHE_VERSION = 'v1';
const APP_SHELL_CACHE = `autolearn-shell-${CACHE_VERSION}`;
const ASSET_CACHE = `autolearn-assets-${CACHE_VERSION}`;
const VALID_CACHES = [APP_SHELL_CACHE, ASSET_CACHE];

const PRECACHE_URLS = [
  '/',
  '/index.html',
  '/manifest.json',
  '/offline.html',
  '/icons/icon-192.png',
  '/icons/icon-512.png',
  '/icons/icon-maskable-512.png',
  '/icons/apple-touch-icon.png',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(APP_SHELL_CACHE).then((cache) =>
      Promise.allSettled(
        PRECACHE_URLS.map((url) =>
          fetch(url, { cache: 'no-cache' }).then((resp) => {
            if (resp && resp.ok) {
              return cache.put(url, resp);
            }
            return null;
          })
        )
      )
    )
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((k) => !VALID_CACHES.includes(k))
            .map((oldKey) => caches.delete(oldKey))
        )
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener('message', (event) => {
  if (!event.data) return;
  if (event.data.type === 'SKIP_WAITING') {
    self.skipWaiting();
  }
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // NEVER cache authenticated requests or any /api/* endpoint (protects sensitive user data)
  if (request.headers.has('Authorization') || url.pathname.startsWith('/api/')) {
    event.respondWith(
      fetch(request).catch(
        () =>
          new Response(
            JSON.stringify({
              ok: false,
              offline: true,
              error: 'You are currently offline. Saved course lessons remain available in Offline Mode.',
            }),
            {
              status: 503,
              headers: {
                'Content-Type': 'application/json',
                'Cache-Control': 'no-store',
              },
            }
          )
      )
    );
    return;
  }

  // SPA navigation requests: Network-first, falling back to cached app shell (/index.html) or /offline.html
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response && response.ok && response.type === 'basic') {
            const copy = response.clone();
            caches.open(APP_SHELL_CACHE).then((cache) => cache.put('/index.html', copy));
          }
          return response;
        })
        .catch(async () => {
          const shellCache = await caches.open(APP_SHELL_CACHE);
          const cachedIndex = (await shellCache.match('/index.html')) || (await shellCache.match('/'));
          if (cachedIndex) return cachedIndex;
          const offlineFallback = await shellCache.match('/offline.html');
          return offlineFallback || new Response('Offline', { status: 503 });
        })
    );
    return;
  }

  // Static app assets (/static/*, /icons/*, /manifest.json): Stale-While-Revalidate
  const isStaticAsset =
    url.pathname.startsWith('/static/') ||
    url.pathname.startsWith('/icons/') ||
    url.pathname === '/manifest.json' ||
    url.pathname === '/offline.html';

  if (isStaticAsset) {
    event.respondWith(
      caches.open(ASSET_CACHE).then((cache) =>
        cache.match(request).then((cached) => {
          const networkFetch = fetch(request)
            .then((networkResp) => {
              if (networkResp && networkResp.ok && networkResp.type === 'basic') {
                cache.put(request, networkResp.clone());
              }
              return networkResp;
            })
            .catch(() => cached);
          return cached || networkFetch;
        })
      )
    );
  }
});
