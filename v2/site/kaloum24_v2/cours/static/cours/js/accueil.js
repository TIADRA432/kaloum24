(function () {
  "use strict";
  var P = window.K24Cours;
  document.querySelectorAll("[data-lecon]").forEach(function (a) {
    var l = P.lecon(a.getAttribute("data-lecon"));
    if (l) a.querySelector("[data-etat]").textContent = "Faite, meilleur score " + l.meilleur + " %";
  });
  var dus = P.motsDus().length, reprise = document.querySelector("[data-reprise]");
  if (dus && reprise) {
    reprise.hidden = false;
    reprise.querySelector("a").textContent = "Réviser " + dus + (dus > 1 ? " mots" : " mot");
  }
  var oublier = document.querySelector("[data-oublier]");
  if (oublier && !P.vide()) {
    oublier.hidden = false;
    oublier.addEventListener("click", function () {
      if (oublier.dataset.sur) { P.oublier(); location.reload(); return; }
      oublier.dataset.sur = "1"; oublier.textContent = "Appuie encore pour tout effacer";
    });
  }
})();
