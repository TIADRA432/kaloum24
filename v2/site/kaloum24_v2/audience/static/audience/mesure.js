/* Mesure d'audience first-party Kaloum24 :
   - Volume de base (vue agrégée, sans cookie ni PII)
   - Profondeur de lecture, partages et temps actif : UNIQUEMENT avec accord statistiques (k24_cookie_consent=granted) */
(function () {
  var ENDPOINT = "/audience/mesure/";
  var chemin = window.location.pathname || "/";
  if (/^\/(admin|django-admin|static|media|audience|compte|interaction|alertes|healthz)/.test(chemin)) return;

  var titre = (document.title || "").slice(0, 180);
  var rubEl = document.querySelector("[data-k24-rubrique]");
  var rubrique = rubEl ? (rubEl.getAttribute("data-k24-rubrique") || "").slice(0, 80) : "";

  function envoyer(typeEvt, extra) {
    var payload = { type: typeEvt, chemin: chemin, titre: titre, rubrique: rubrique };
    if (extra && extra.duree) payload.duree = extra.duree;
    try {
      fetch(ENDPOINT, {
        method: "POST",
        keepalive: true,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }).catch(function () {});
    } catch (_) {}
  }

  // 1. Vue agrégée de base (sans cookie ni donnée personnelle)
  envoyer("vue");

  // 2. Suivi comportemental détaillé : activé seulement après accord explicite
  var detailActif = false;
  var debut = Date.now();
  var envoye50 = false;
  var envoye100 = false;
  var tempsEnvoye = false;

  function aAccord() {
    try { return localStorage.getItem("k24_cookie_consent") === "granted"; } catch (_) { return false; }
  }

  function activerDetail() {
    if (detailActif || !aAccord()) return;
    detailActif = true;

    var corps = document.getElementById("art-corps");
    if (corps) {
      var verifierScroll = function () {
        var rect = corps.getBoundingClientRect();
        var hauteur = corps.offsetHeight || 1;
        var vu = Math.min(hauteur, Math.max(0, window.innerHeight - rect.top));
        var ratio = vu / hauteur;
        if (!envoye50 && ratio >= 0.5) {
          envoye50 = true;
          envoyer("lecture_50");
        }
        if (!envoye100 && ratio >= 0.9) {
          envoye100 = true;
          envoyer("lecture_100");
        }
      };
      window.addEventListener("scroll", verifierScroll, { passive: true });
      verifierScroll();
    }

    document.addEventListener("click", function (e) {
      if (!aAccord()) return;
      var cible = e.target && e.target.closest ? e.target.closest(".art-partage a, .art-partage button, [data-partage]") : null;
      if (cible) envoyer("partage");
    });

    function envoyerTemps() {
      if (tempsEnvoye || !aAccord()) return;
      var sec = Math.round((Date.now() - debut) / 1000);
      if (sec >= 3) {
        tempsEnvoye = true;
        envoyer("temps", { duree: Math.min(sec, 600) });
      }
    }

    document.addEventListener("visibilitychange", function () {
      if (document.visibilityState === "hidden") envoyerTemps();
    });
    window.addEventListener("pagehide", envoyerTemps);
  }

  activerDetail();
  window.addEventListener("k24:consent-granted", activerDetail);
})();
