/* Service worker Kaloum24 : on ne met jamais en cache l'admin ni les recherches ; pages vues = lisibles hors ligne. */
const VERSION = "k24-{{ version }}";
const COURS_CACHE = "k24-cours-v1";
const DICO_CACHE = "k24-dico-v1";
const DICO = "/pulaar/hors-ligne/";
const PRECACHE = {{ precache|safe }};
const SECOURS = "/hors-ligne/";
const MAX_PAGES = 40;

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll([SECOURS, ...PRECACHE])).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((cles) => Promise.all(cles.filter((c) => c !== VERSION && c !== COURS_CACHE && c !== DICO_CACHE).map((c) => caches.delete(c)))).then(() => self.clients.claim()));
});

const EXCLUS = [
  /^\/admin\//,
  /^\/django-admin\//,
  /^\/search\//,
  /^\/sw\.js$/,
  /^\/documents\//,
  /^\/healthz/,
  /^\/signaler-erreur\//,
  /^\/j-ai-une-info\//,
  /^\/interaction\//,
  /^\/s-inscrire\//,
  /^\/audience\//,
  /^\/compte\//,
  /^\/edition\//,
  /^\/prix\/signaler\//,
  /^\/terrain\/signaler\//,
  /^\/terrain\/export\.geojson$/,
  /^\/pulaar\/cours\/studio\//,
  /^\/pulaar\/proposer\//,
  /^\/pulaar\/api\//,
  /^\/api\//,
  /^\/langue\//,
  /^\/evolutions\/statut\//,
];

async function limiter(cache) {
  const cles = await cache.keys();
  const pages = cles.filter((r) => !r.url.includes("/static/"));
  if (pages.length > MAX_PAGES) await cache.delete(pages[0]);
}

self.addEventListener("fetch", (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== self.location.origin || EXCLUS.some((re) => re.test(url.pathname))) return;

  if (req.mode === "navigate") {
    e.respondWith((async () => {
      try {
        const rep = await fetch(req);
        if (rep.ok) { const c = await caches.open(VERSION); c.put(req, rep.clone()); limiter(c); }
        return rep;
      } catch (_) {
        const garde = await caches.match(req, { ignoreSearch: url.pathname === DICO });
        if (garde) return garde;
        /* Dictionnaire téléchargé : une page pulaar introuvable mène à la recherche hors ligne. */
        if (url.pathname.startsWith("/pulaar/") && url.pathname !== DICO
            && await caches.match(DICO, { cacheName: DICO_CACHE, ignoreSearch: true })) {
          const fiche = url.pathname.match(/^\/pulaar\/terme\/([-\w]+)\/$/);
          return Response.redirect(DICO + (fiche ? "?mot=" + fiche[1] : ""), 302);
        }
        return (await caches.match(SECOURS)) || Response.error();
      }
    })());
    return;
  }

  if (url.pathname.startsWith("/static/")) {
    e.respondWith(caches.match(req).then((hit) => hit || fetch(req).then((rep) => {
      if (rep.ok) { const copie = rep.clone(); caches.open(VERSION).then((c) => c.put(req, copie)); }
      return rep;
    })));
  }
});

/* Alertes : n'affiche que ce que le serveur envoie et n'ouvre que des pages de ce site. */
self.addEventListener("push", (e) => {
  let d = {};
  try { d = e.data.json(); } catch (_) { /* message illisible */ }
  e.waitUntil(self.registration.showNotification(d.titre || "Kaloum24", {
    body: d.texte || "", tag: d.url || "/", icon: "{{ icone }}", badge: "{{ icone }}", data: { url: d.url || "/" },
  }));
});

self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const cible = new URL(e.notification.data.url, self.location.origin);
  if (cible.origin !== self.location.origin) return;
  e.waitUntil(clients.openWindow(cible.href));
});
