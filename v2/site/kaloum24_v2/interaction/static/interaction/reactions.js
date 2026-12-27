(function () {
  var bloc = document.querySelector("[data-k24-react]");
  if (!bloc) return;

  var pageId = bloc.getAttribute("data-page-id");
  var postUrl = bloc.getAttribute("data-url");
  var msgEl = bloc.querySelector("[data-react-msg]");
  var CLE_JETON = "k24_appareil_v1";
  var CLE_CHOIX = "k24_react_" + pageId;

  function obtenirJeton() {
    try {
      var existant = localStorage.getItem(CLE_JETON);
      if (existant && existant.length >= 16) return existant;
      var bytes = new Uint8Array(16);
      if (window.crypto && window.crypto.getRandomValues) {
        window.crypto.getRandomValues(bytes);
      } else {
        for (var i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256);
      }
      var hex = Array.from(bytes, function (b) { return ("0" + b.toString(16)).slice(-2); }).join("");
      localStorage.setItem(CLE_JETON, hex);
      return hex;
    } catch (_) {
      return "";
    }
  }

  function lireChoix() {
    try { return JSON.parse(localStorage.getItem(CLE_CHOIX) || "{}"); } catch (_) { return {}; }
  }

  function sauverChoix(obj) {
    try { localStorage.setItem(CLE_CHOIX, JSON.stringify(obj)); } catch (_) {}
  }

  var choix = lireChoix();
  var boutons = bloc.querySelectorAll("[data-react-type]");
  boutons.forEach(function (btn) {
    var code = btn.getAttribute("data-react-type");
    if (choix[code]) btn.setAttribute("aria-pressed", "true");
    btn.addEventListener("click", function () {
      var jeton = obtenirJeton();
      if (!jeton) {
        if (msgEl) msgEl.textContent = "Impossible d'enregistrer la réaction sur ce navigateur.";
        return;
      }
      btn.disabled = true;
      fetch(postUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ type: code, jeton: jeton }),
      })
        .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
        .then(function (res) {
          if (!res.ok || !res.d || !res.d.ok) {
            if (msgEl) msgEl.textContent = (res.d && res.d.erreur) || "Réaction non enregistrée pour le moment.";
            return;
          }
          choix[code] = !!res.d.actif;
          sauverChoix(choix);
          btn.setAttribute("aria-pressed", res.d.actif ? "true" : "false");
          if (res.d.counts) {
            Object.keys(res.d.counts).forEach(function (k) {
              var span = bloc.querySelector('[data-react-count="' + k + '"]');
              if (span) span.textContent = String(res.d.counts[k]);
            });
          }
          if (msgEl) msgEl.textContent = res.d.actif ? "Merci pour votre avis." : "Réaction retirée.";
        })
        .catch(function () {
          if (msgEl) msgEl.textContent = "Connexion indisponible.";
        })
        .finally(function () {
          btn.disabled = false;
        });
    });
  });
})();
