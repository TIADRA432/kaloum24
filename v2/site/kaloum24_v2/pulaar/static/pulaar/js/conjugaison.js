/* Onglets de conjugaison par parler sur la fiche d'un verbe.
   Amélioration progressive : sans JavaScript, tous les parlers restent affichés. */
(function () {
  var barre = document.querySelector("[data-conj-tabs]");
  if (!barre) return;
  var onglets = Array.prototype.slice.call(barre.querySelectorAll("[data-conj-tab]"));
  var panneaux = Array.prototype.slice.call(document.querySelectorAll("[data-conj-panel]"));
  if (onglets.length < 2 || !panneaux.length) return;

  barre.setAttribute("role", "tablist");

  function activer(code, focus) {
    onglets.forEach(function (btn) {
      var actif = btn.getAttribute("data-conj-tab") === code;
      btn.classList.toggle("is-active", actif);
      btn.setAttribute("aria-selected", actif ? "true" : "false");
      btn.removeAttribute("aria-pressed");
      btn.setAttribute("tabindex", actif ? "0" : "-1");
      if (focus && actif) btn.focus();
    });
    panneaux.forEach(function (panneau) {
      panneau.hidden = panneau.getAttribute("data-conj-panel") !== code;
    });
  }

  onglets.forEach(function (btn, index) {
    btn.setAttribute("role", "tab");
    btn.addEventListener("click", function () {
      activer(btn.getAttribute("data-conj-tab"), false);
    });
    btn.addEventListener("keydown", function (ev) {
      if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") return;
      ev.preventDefault();
      var delta = ev.key === "ArrowRight" ? 1 : -1;
      var suivant = onglets[(index + delta + onglets.length) % onglets.length];
      activer(suivant.getAttribute("data-conj-tab"), true);
    });
  });

  panneaux.forEach(function (panneau) {
    panneau.setAttribute("role", "tabpanel");
  });

  var initial = barre.querySelector("[data-conj-tab].is-active") || onglets[0];
  activer(initial.getAttribute("data-conj-tab"), false);
})();
