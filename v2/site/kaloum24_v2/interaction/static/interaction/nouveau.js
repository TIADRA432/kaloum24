(function () {
  var bloc = document.querySelector("[data-k24-nouveau]");
  var dataEl = document.getElementById("k24-recents-data");
  if (!bloc || !dataEl) return;

  var CLE = "k24_derniere_visite";
  var articles = [];
  try { articles = JSON.parse(dataEl.textContent || "[]"); } catch (_) { return; }
  if (!articles.length) return;

  var maintenant = new Date().toISOString();
  var precedente = null;
  try { precedente = localStorage.getItem(CLE); } catch (_) { return; }

  if (!precedente) {
    try { localStorage.setItem(CLE, maintenant); } catch (_) {}
    return;
  }

  var tPrec = Date.parse(precedente);
  if (isNaN(tPrec)) {
    try { localStorage.setItem(CLE, maintenant); } catch (_) {}
    return;
  }

  var nouveaux = articles.filter(function (a) {
    var t = Date.parse(a.iso || "");
    return !isNaN(t) && t > tPrec;
  });

  if (!nouveaux.length) {
    try { localStorage.setItem(CLE, maintenant); } catch (_) {}
    return;
  }

  var titreEl = bloc.querySelector("[data-nouveau-titre]");
  var listeEl = bloc.querySelector("[data-nouveau-liste]");
  var fermerBtn = bloc.querySelector("[data-nouveau-fermer]");

  if (titreEl) {
    titreEl.textContent = "Nouveau depuis votre dernière visite (" + nouveaux.length + " article" + (nouveaux.length > 1 ? "s" : "") + ")";
  }
  if (listeEl) {
    nouveaux.slice(0, 3).forEach(function (a) {
      var li = document.createElement("li");
      var link = document.createElement("a");
      link.href = a.url || "/";
      link.textContent = a.titre || "";
      li.appendChild(link);
      listeEl.appendChild(li);
    });
  }
  bloc.hidden = false;

  if (fermerBtn) {
    fermerBtn.addEventListener("click", function () {
      try { localStorage.setItem(CLE, maintenant); } catch (_) {}
      bloc.hidden = true;
    });
  }
})();
