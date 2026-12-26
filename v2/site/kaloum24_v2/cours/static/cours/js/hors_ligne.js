/* Enregistrement volontaire des leçons publiées pour réviser hors ligne (zéro donnée consommée sans clic). */
(function () {
  "use strict";
  var CACHE = "k24-cours-v1";
  var META = "k24-cours-hl-v1";
  var bloc = document.querySelector("[data-hors-ligne]");
  var src = document.getElementById("hors-ligne-json");
  if (!bloc || !src || !("caches" in window) || !("fetch" in window)) return;

  var donnees;
  try { donnees = JSON.parse(src.textContent); } catch (e) { return; }
  var urls = (donnees.pages || []).concat(donnees.statiques || []);
  if (!urls.length) return;

  var btn = bloc.querySelector("[data-hl-sauver]");
  var retirer = bloc.querySelector("[data-hl-retirer]");
  var etat = bloc.querySelector("[data-hl-etat]");
  bloc.hidden = false;

  function lireMeta() {
    try { return JSON.parse(localStorage.getItem(META) || "null"); } catch (e) { return null; }
  }
  function ecrireMeta(obj) {
    try {
      if (obj) localStorage.setItem(META, JSON.stringify(obj));
      else localStorage.removeItem(META);
    } catch (e) { /* navigation privée */ }
  }
  function formaterDate(ts) {
    try {
      return new Date(ts).toLocaleDateString("fr-FR", { day: "numeric", month: "long" });
    } catch (e) { return ""; }
  }
  function rafraichirEtat() {
    var meta = lireMeta();
    if (!navigator.onLine) {
      etat.textContent = meta
        ? "Hors ligne : copie du " + formaterDate(meta.le) + " disponible (" + meta.pages + " pages)."
        : "Tu es hors ligne.";
    } else if (meta) {
      etat.textContent = "Enregistré hors ligne le " + formaterDate(meta.le) + " (" + meta.pages + " pages).";
    } else {
      etat.textContent = "Garde tes leçons publiées sur cet appareil pour réviser sans connexion.";
    }
    if (btn) btn.textContent = meta ? "Mettre à jour la copie hors ligne" : "Enregistrer pour hors ligne";
    if (retirer) retirer.hidden = !meta;
  }

  btn.addEventListener("click", async function () {
    btn.disabled = true;
    if (retirer) retirer.disabled = true;
    var ok = 0, pagesOk = 0, nbPages = (donnees.pages || []).length;
    try {
      var cache = await caches.open(CACHE);
      for (var i = 0; i < urls.length; i++) {
        etat.textContent = "Enregistrement… " + (i + 1) + " / " + urls.length;
        try {
          var rep = await fetch(urls[i], { credentials: "same-origin" });
          if (rep.ok) {
            await cache.put(urls[i], rep.clone());
            ok++;
            if (i < nbPages) pagesOk++;
          }
        } catch (e) { /* continue les autres URLs */ }
      }
      if (pagesOk > 0) {
        ecrireMeta({ le: Date.now(), pages: pagesOk, total: urls.length, ok: ok });
      }
      if (ok === urls.length) {
        etat.textContent = "Prêt hors ligne (" + pagesOk + " pages enregistrées).";
      } else {
        etat.textContent = ok + " sur " + urls.length + " éléments enregistrés — réessaie avec du réseau.";
      }
    } catch (e) {
      etat.textContent = "Impossible d'enregistrer pour le moment.";
    } finally {
      btn.disabled = false;
      if (retirer) retirer.disabled = false;
      if (pagesOk > 0 && btn) btn.textContent = "Mettre à jour la copie hors ligne";
      if (pagesOk > 0 && retirer) retirer.hidden = false;
    }
  });

  if (retirer) {
    retirer.addEventListener("click", async function () {
      try { await caches.delete(CACHE); } catch (e) { /* rien */ }
      ecrireMeta(null);
      rafraichirEtat();
    });
  }

  window.addEventListener("online", rafraichirEtat);
  window.addEventListener("offline", rafraichirEtat);
  rafraichirEtat();
})();
