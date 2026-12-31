/* Dictionnaire pulaar hors ligne : le fichier des fiches publiques est gardé dans le cache du
   téléphone, la recherche se fait sur place. Tout s'affiche avec textContent (jamais innerHTML). */
(function () {
  "use strict";
  var zone = document.getElementById("dico");
  if (!zone) return;

  var CACHE = "k24-dico-v1", LIMITE = 40;
  var URL_DONNEES = zone.dataset.donnees, URL_VERSION = zone.dataset.version, PAGE = zone.dataset.page;
  var etat = document.getElementById("dico-etat");
  var boutonCharger = document.getElementById("dico-telecharger");
  var boutonSupprimer = document.getElementById("dico-supprimer");
  var recherche = document.getElementById("dico-recherche");
  var champ = document.getElementById("dico-q");
  var liste = document.getElementById("dico-resultats");
  var compte = document.getElementById("dico-compte");
  var donnees = null, index = null, parSlug = null;

  /* Même règle que cle_recherche (pulaar/slug.py). */
  var LETTRES = { "ɓ": "b", "Ɓ": "b", "ɗ": "d", "Ɗ": "d", "ƴ": "y", "Ƴ": "y", "ŋ": "ng", "Ŋ": "ng",
                  "ñ": "n", "Ñ": "n", "ɲ": "ny", "Ɲ": "ny", "ɛ": "e", "Ɛ": "e", "ɔ": "o", "Ɔ": "o",
                  "ʼ": "", "’": "" };
  function cle(texte) {
    return String(texte).replace(/[ɓƁɗƊƴƳŋŊñÑɲƝɛƐɔƆʼ’]/g, function (c) { return LETTRES[c]; })
      .normalize("NFKD").replace(/[^\x00-\x7f]/g, "").toLowerCase()
      .replace(/[^a-z0-9\s]/g, " ").replace(/\s+/g, " ").trim();
  }

  /* Même règle que cle_traduction : « œil » ne doit pas devenir « il », les apostrophes comptent pareil. */
  function cleTraduction(texte) {
    return cle(String(texte).replace(/[œŒ]/g, "oe").replace(/[æÆ]/g, "ae").replace(/[’ʼ]/g, "'"));
  }

  /* Entrée : [slug, lemme, nature, classe, source, définitions, formes, traductions, exemples] */
  function indexer(d) {
    donnees = d;
    parSlug = new Map();
    index = d.entrees.map(function (e) {
      parSlug.set(e[0], e);
      return { e: e, l: cle(e[1]), f: e[6].map(function (f) { return cle(f[0]); }),
               t: e[7].map(function (t) { return cleTraduction(t[1]); }), d: null };
    });
  }

  function rang(x, q, qt) {
    if (x.l === q) return 1;
    if (x.f.indexOf(q) !== -1) return 2;
    if (x.t.indexOf(qt) !== -1) return 3;
    if (x.l.indexOf(q) === 0) return 4;
    if (q.length < 2) return 0;
    if (x.l.indexOf(q) !== -1) return 5;
    if (x.f.some(function (f) { return f.indexOf(q) === 0; })) return 6;
    if (x.t.some(function (t) { return t.indexOf(qt) !== -1; })) return 7;
    if (q.length < 3) return 0;
    if (x.d === null) x.d = cle(x.e[5].join(" "));
    return x.d.indexOf(q) !== -1 ? 8 : 0;
  }

  function el(nom, texte, attributs) {
    var n = document.createElement(nom);
    if (texte) n.textContent = texte;
    for (var a in attributs || {}) n.setAttribute(a, attributs[a]);
    return n;
  }

  function fiche(e) {
    var li = el("li");
    li.appendChild(el("h2", e[1], { lang: "ff" }));
    var nature = [e[2], e[3] && "classe " + e[3]].filter(Boolean).join(" · ");
    if (nature) li.appendChild(el("p", nature, { "class": "tc-meta" }));
    var pluriels = e[6].filter(function (f) { return f[1] === "plural"; }).map(function (f) { return f[0]; });
    var autres = e[6].filter(function (f) { return f[1] !== "plural"; }).map(function (f) { return f[0]; });
    if (pluriels.length) li.appendChild(el("p", "Pluriel : " + pluriels.join(", ")));
    if (autres.length) li.appendChild(el("p", "Autres formes : " + autres.join(", ")));
    e[5].forEach(function (texte, i) {
      li.appendChild(el("p", (e[5].length > 1 ? (i + 1) + ". " : "") + texte, { lang: "ff" }));
    });
    if (e[7].length) {
      li.appendChild(el("p", e[7].map(function (t) { return t[0] + " : " + t[1]; }).join(" ; ")));
    }
    e[8].forEach(function (x) {
      li.appendChild(el("p", "« " + x[0] + " »" + (x[1] ? " — " + x[1] : ""), { lang: "ff" }));
    });
    var s = donnees.sources[e[4]];
    if (s) li.appendChild(el("p", "Source : " + s[0] + (s[1] ? " (" + s[1] + ")" : ""), { "class": "tc-meta" }));
    return li;
  }

  function chercher() {
    var q = cle(champ.value), qt = cleTraduction(champ.value);
    liste.textContent = "";
    compte.textContent = "";
    if (!q || !index) return;
    var trouves = [];
    index.forEach(function (x) {
      var r = rang(x, q, qt);
      if (r) trouves.push([r, x.l.length, x.e]);
    });
    trouves.sort(function (a, b) { return a[0] - b[0] || a[1] - b[1]; });
    compte.textContent = !trouves.length ? "Aucun mot trouvé."
      : trouves.length > LIMITE ? "Les " + LIMITE + " premiers sur " + trouves.length + " mots."
      : trouves.length + " mot" + (trouves.length > 1 ? "s" : "");
    trouves.slice(0, LIMITE).forEach(function (t) { liste.appendChild(fiche(t[2])); });
  }

  function montrer() {
    recherche.hidden = false;
    boutonSupprimer.hidden = false;
    boutonCharger.hidden = true;
    etat.textContent = donnees.entrees.length.toLocaleString("fr-FR") + (donnees.entrees.length > 1 ? " mots" : " mot") + " sur ce téléphone.";
    var mot = new URLSearchParams(location.search).get("mot");
    if (mot && parSlug.has(mot) && !champ.value) champ.value = parSlug.get(mot)[1];
    chercher();
  }

  /* Garde aussi la page, ses styles, scripts et polices, pour qu'elle s'ouvre sans réseau. */
  async function garderPage(cache) {
    var urls = [PAGE].concat(zone.dataset.polices.split(" "));
    document.querySelectorAll('link[rel="stylesheet"], script[src], img[src]').forEach(function (n) {
      var u = new URL(n.href || n.src, location.href);
      if (u.origin === location.origin) urls.push(u.pathname);
    });
    await Promise.all(urls.map(function (u) { return cache.add(u).catch(function (err) {
      if (u === PAGE) throw err;
    }); }));
  }

  async function telecharger() {
    var rep = await fetch(URL_DONNEES, { cache: "no-store" });
    if (!rep.ok) throw new Error("HTTP " + rep.status);
    var texte = await rep.text();
    var d = JSON.parse(texte);
    var cache = await caches.open(CACHE);
    await garderPage(cache);
    await cache.put(URL_DONNEES, new Response(texte, { headers: { "Content-Type": "application/json" } }));
    indexer(d);
  }

  boutonCharger.addEventListener("click", async function () {
    boutonCharger.disabled = true;
    etat.textContent = "Téléchargement en cours, gardez cette page ouverte…";
    try {
      await telecharger();
      if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(function () {});
      montrer();
    } catch (err) {
      etat.textContent = "Le téléchargement a échoué. Vérifiez la connexion et l'espace libre, puis réessayez.";
    }
    boutonCharger.disabled = false;
  });

  boutonSupprimer.addEventListener("click", async function () {
    await caches.delete(CACHE);
    donnees = index = parSlug = null;
    liste.textContent = compte.textContent = champ.value = "";
    recherche.hidden = boutonSupprimer.hidden = true;
    boutonCharger.hidden = false;
    etat.textContent = "Dictionnaire supprimé de ce téléphone.";
  });

  champ.form.addEventListener("submit", function (ev) { ev.preventDefault(); chercher(); champ.blur(); });
  var attente;
  champ.addEventListener("input", function () { clearTimeout(attente); attente = setTimeout(chercher, 200); });

  (async function demarrer() {
    if (!("caches" in window) || !("serviceWorker" in navigator)) {
      etat.textContent = "Ce navigateur ne permet pas le mode hors ligne.";
      return;
    }
    var garde = await caches.match(URL_DONNEES, { cacheName: CACHE });
    if (garde) {
      try { indexer(await garde.json()); montrer(); }
      catch (e) { await caches.delete(CACHE); garde = null; }
    }
    try {
      var rep = await fetch(URL_VERSION, { cache: "no-store" });
      if (!rep.ok) throw new Error("HTTP " + rep.status);
      var info = await rep.json();
      if (!garde) {
        boutonCharger.hidden = false;
        etat.textContent = info.entrees.toLocaleString("fr-FR") + " mots à télécharger. Préférez le Wi-Fi.";
      } else if (info.version !== donnees.version) {
        etat.textContent += " Mise à jour en cours…";
        await telecharger();
        montrer();
      } else {
        await garderPage(await caches.open(CACHE));
      }
    } catch (e) {
      if (!garde) etat.textContent = "Pas de connexion : téléchargez le dictionnaire quand le réseau revient.";
    }
  })();
})();
