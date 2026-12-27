(function () {
  var bloc = document.querySelector("[data-k24-sondage]");
  if (!bloc) return;

  var sondageId = bloc.getAttribute("data-sondage-id");
  var postUrl = bloc.getAttribute("data-url");
  var clos = bloc.getAttribute("data-clos") === "1";
  var choixBox = bloc.querySelector("[data-sondage-choix]");
  var resBox = bloc.querySelector("[data-sondage-res]");
  var totalEl = bloc.querySelector("[data-sondage-total]");
  var msgEl = bloc.querySelector("[data-sondage-msg]");
  var CLE_JETON = "k24_appareil_v1";
  var CLE_VOTE = "k24_sondage_" + sondageId;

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

  function afficherResultats(data) {
    if (choixBox) choixBox.hidden = true;
    if (resBox) resBox.hidden = false;
    if (data && Array.isArray(data.options)) {
      data.options.forEach(function (o) {
        var ligne = bloc.querySelector('[data-res-option="' + o.id + '"]');
        if (!ligne) return;
        var pctEl = ligne.querySelector("[data-res-pct]");
        var barreEl = ligne.querySelector("[data-res-barre]");
        if (pctEl) pctEl.textContent = o.pct + " % (" + o.votes + ")";
        if (barreEl) barreEl.style.width = o.pct + "%";
      });
    }
    if (totalEl && data && typeof data.total === "number") {
      totalEl.textContent = data.total + " participation" + (data.total > 1 ? "s" : "") + ".";
    }
  }

  if (clos) return;

  try {
    if (localStorage.getItem(CLE_VOTE)) {
      if (choixBox) choixBox.hidden = true;
      if (resBox) resBox.hidden = false;
      return;
    }
  } catch (_) {}

  var boutons = bloc.querySelectorAll("[data-option-id]");
  boutons.forEach(function (btn) {
    btn.addEventListener("click", function () {
      var jeton = obtenirJeton();
      var optionId = parseInt(btn.getAttribute("data-option-id"), 10);
      if (!jeton || isNaN(optionId)) {
        if (msgEl) msgEl.textContent = "Impossible d'enregistrer votre vote sur ce navigateur.";
        return;
      }
      boutons.forEach(function (b) { b.disabled = true; });
      fetch(postUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ option_id: optionId, jeton: jeton }),
      })
        .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
        .then(function (res) {
          if (res.d && (res.ok || res.d.deja_vote)) {
            try { localStorage.setItem(CLE_VOTE, String(optionId)); } catch (_) {}
            afficherResultats(res.d);
            if (msgEl) msgEl.textContent = res.ok ? "Merci pour votre participation." : (res.d.erreur || "");
          } else {
            boutons.forEach(function (b) { b.disabled = false; });
            if (msgEl) msgEl.textContent = (res.d && res.d.erreur) || "Vote non enregistré pour le moment.";
          }
        })
        .catch(function () {
          boutons.forEach(function (b) { b.disabled = false; });
          if (msgEl) msgEl.textContent = "Connexion indisponible.";
        });
    });
  });
})();
