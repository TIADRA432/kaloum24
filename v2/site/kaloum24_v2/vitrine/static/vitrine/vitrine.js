/* Vitrine : filtres appliqués dès qu'on coche, visionneuse plein écran des photos d'une réalisation. */
(function () {
  "use strict";
  // Filtres repliés sur téléphone (sauf s'il y en a d'actifs), dépliés sur grand écran.
  var bloc_filtres = document.getElementById("vit-filtres-bloc");
  if (bloc_filtres && window.matchMedia("(min-width: 900px)").matches) bloc_filtres.open = true;
  var filtres = document.querySelector("form[data-auto]");
  if (filtres) {
    filtres.addEventListener("change", function () { filtres.submit(); });
  }

  var bloc = document.getElementById("vit-photos");
  if (!bloc || !window.PhotoSwipe) return;
  var liens = Array.prototype.slice.call(bloc.querySelectorAll("a[data-l]"));
  var source = liens.map(function (a) {
    return { src: a.href, width: Number(a.getAttribute("data-l")), height: Number(a.getAttribute("data-h")),
             alt: (a.querySelector("img") || {}).alt || "" };
  });
  liens.forEach(function (a, i) {
    a.addEventListener("click", function (e) {
      e.preventDefault();
      new window.PhotoSwipe({ dataSource: source, index: i, bgOpacity: 0.94, closeTitle: "Fermer",
        zoomTitle: "Zoomer", arrowPrevTitle: "Précédente", arrowNextTitle: "Suivante",
        errorMsg: "La photo n'a pas pu être chargée." }).init();
    });
  });
})();
