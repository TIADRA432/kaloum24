/* Entraînement dynamique tiré du dictionnaire pulaar : réutilise K24Jeu sans toucher aux révisions des leçons. */
(function () {
  "use strict";
  var J = window.K24Jeu, el = J.el;
  var zone = document.querySelector("[data-entrainer]");
  var bloc = document.getElementById("exercices-dico-json");
  if (!zone || !bloc) return;
  var exercices = JSON.parse(bloc.textContent);
  if (!exercices.length) return;

  var jauge = el("p", "co-compte"), carte = el("div");
  zone.appendChild(jauge);
  zone.appendChild(carte);

  J.lancer(carte, exercices, {
    avancer: function (f, t) {
      jauge.textContent = f < t ? "Question " + (f + 1) + " sur " + t : "On reprend tes erreurs";
    },
    noter: function () { /* L'entraînement libre sur le dictionnaire ne modifie pas les révisions des leçons. */ },
    fin: function (r) {
      jauge.textContent = "";
      carte.textContent = "";
      var b = el("div", "co-bilan");
      var h = el("p", "co-bilan__score", r.justes + " sur " + r.total);
      h.tabIndex = -1;
      b.appendChild(h);
      var msg = r.score === 100 ? "Sans faute. Tu peux relancer une nouvelle série."
        : r.score >= 70 ? "Bien joué. Une nouvelle série t'attend avec d'autres mots."
        : "Bon entraînement. Relance une série pour consolider ces mots.";
      b.appendChild(el("p", "", msg));
      var actions = el("div", "co-bilan__actions");
      var relancer = el("a", "tc-bouton", "Nouvelle série");
      relancer.href = zone.getAttribute("data-relancer") || window.location.href;
      actions.appendChild(relancer);
      var accueil = el("a", "tc-retirer", "Toutes les leçons");
      accueil.href = zone.getAttribute("data-accueil");
      actions.appendChild(accueil);
      b.appendChild(actions);
      carte.appendChild(b);
      h.focus();
    }
  });
})();
