/* Leçon pas à pas. Sans JavaScript, la page entière reste lisible d'un trait. */
(function () {
  "use strict";
  var P = window.K24Cours, J = window.K24Jeu, el = J.el;
  var racine = document.querySelector(".co-lecon[data-lecon]"); if (!racine) return;
  var etapes = Array.prototype.slice.call(racine.querySelectorAll(".co-etape"));
  var avance = racine.querySelector("[data-avance]"), suivant = racine.querySelector("[data-suivant]"), ici = 0;

  etapes.forEach(function () { avance.appendChild(el("span")); });
  avance.hidden = false; avance.setAttribute("aria-valuemax", etapes.length);

  function montrer(n, defiler) {
    ici = n;
    etapes.forEach(function (e, i) { e.hidden = i !== n; });
    avance.querySelectorAll("span").forEach(function (s, i) { s.className = i < n ? "est-fait" : i === n ? "est-ici" : ""; });
    avance.setAttribute("aria-valuenow", n + 1);
    suivant.hidden = n === etapes.length - 1;
    if (n === etapes.length - 1) jouer();
    if (defiler) {
      racine.scrollIntoView({ block: "start" });
      etapes[n].querySelector("h2").focus({ preventScroll: true });
    }
  }
  suivant.querySelector("button").addEventListener("click", function () { montrer(ici + 1, true); });
  avance.addEventListener("click", function (ev) {
    var i = Array.prototype.indexOf.call(avance.children, ev.target); if (i >= 0 && i < ici) montrer(i, true);
  });

  /* Dialogue : l'écouter en entier, ou cacher le français pour se tester. */
  racine.querySelectorAll("[data-dialogue]").forEach(function (zone) {
    var tout = zone.querySelector("[data-suite-sons]"), lignes = Array.prototype.slice.call(zone.querySelectorAll(".co-replique"));
    var outils = zone.querySelector(".co-dialogue__outils");
    if (!outils) { outils = el("p", "co-dialogue__outils"); zone.insertBefore(outils, zone.firstChild); }
    function marquer(i) { lignes.forEach(function (l, k) { l.classList.toggle("est-ici", k === i); }); }
    if (tout) {
      tout.hidden = false;
      tout.addEventListener("click", function () {
        (function suite(i) {
          marquer(i); if (i >= lignes.length) return;
          J.jouer(lignes[i].querySelector("[data-son]").getAttribute("data-son"), function () { setTimeout(function () { suite(i + 1); }, 350); });
        })(0);
      });
    }
    var cacher = el("button", "tc-retirer", "Cacher le français"); cacher.type = "button"; cacher.setAttribute("aria-pressed", "false");
    cacher.addEventListener("click", function () {
      var oui = zone.classList.toggle("sans-francais");
      cacher.textContent = oui ? "Montrer le français" : "Cacher le français"; cacher.setAttribute("aria-pressed", oui);
    });
    outils.appendChild(cacher);
  });

  /* Laboratoire : une ligne, une colonne, le mot obtenu. Une case vide le dit, rien n'est fabriqué. */
  racine.querySelectorAll("[data-labo]").forEach(function (zone) {
    var d = JSON.parse(document.getElementById(zone.getAttribute("data-labo")).textContent);
    var etat = { l: 0, c: 0 }, labo = el("div", "co-labo"), sortie = el("div", "co-labo__sortie");
    sortie.setAttribute("aria-live", "polite");
    function groupe(nom, valeurs, cle, ff) {
      var g = el("div", "co-labo__groupe"); g.setAttribute("role", "group"); g.setAttribute("aria-label", nom);
      valeurs.forEach(function (v, i) {
        var b = el("button", "", v); b.type = "button"; if (ff) b.lang = "ff"; b.setAttribute("aria-pressed", i === etat[cle]);
        b.addEventListener("click", function () {
          etat[cle] = i;
          g.querySelectorAll("button").forEach(function (x, k) { x.setAttribute("aria-pressed", k === i); });
          rendre();
        });
        g.appendChild(b);
      });
      return g;
    }
    function rendre() {
      var m = d.lignes[etat.l].mots[etat.c]; sortie.textContent = "";
      if (!m) {
        sortie.className = "co-labo__sortie co-labo__sortie--vide";
        sortie.appendChild(el("p", "", "Cette forme n'est pas dans nos sources. On ne l'invente pas.")); return;
      }
      sortie.className = "co-labo__sortie";
      var p = el("p", "co-mot"); p.lang = "ff"; p.innerHTML = m.html; sortie.appendChild(p); /* HTML échappé par le serveur */
      sortie.appendChild(el("p", "co-sens", m.sens));
      if (m.son) sortie.appendChild(J.boutonSon(m.son, m.forme));
    }
    labo.appendChild(groupe("Mot de départ", d.lignes.map(function (x) { return x.etiquette; }), "l", true));
    labo.appendChild(groupe("Ce qui change", d.colonnes, "c", false));
    labo.appendChild(sortie); rendre();
    zone.querySelector(".co-paires").hidden = true; zone.appendChild(labo);
  });

  var zone = racine.querySelector("[data-jeu]"), lance = false;
  function jouer() {
    if (lance) return; lance = true;
    var exercices = JSON.parse(document.getElementById(zone.getAttribute("data-jeu")).textContent);
    var jauge = el("p", "co-compte"), carte = el("div"); zone.textContent = ""; zone.appendChild(jauge); zone.appendChild(carte);
    if (!exercices.length) { carte.appendChild(el("p", "", "Pas encore d'exercice pour cette leçon.")); return; }
    J.lancer(carte, exercices, {
      avancer: function (f, t) { jauge.textContent = "Question " + Math.min(f + 1, t) + " sur " + t; if (f >= t) jauge.textContent = "On reprend tes erreurs"; },
      noter: function (id, juste, premier) { if (premier) P.noterMot(id, juste); },
      fin: function (r) {
        P.finirLecon(racine.getAttribute("data-lecon"), r.score);
        jauge.textContent = ""; carte.textContent = "";
        var b = el("div", "co-bilan"), h = el("p", "co-bilan__score", r.justes + " sur " + r.total); h.tabIndex = -1;
        b.appendChild(h);
        b.appendChild(el("p", "", r.score >= 80 ? "Tu peux passer à la suite." :
          "Refais la leçon avant de continuer\u00a0: vise " + Math.ceil(r.total * 0.8) + " bonnes réponses."));
        b.appendChild(el("p", "co-indice", "Les mots reviennent en révision\u00a0: demain pour tes erreurs, dans trois jours pour les autres."));
        var actions = el("p", "co-bilan__actions"), suite = zone.getAttribute("data-suite");
        function lien(texte, href, second) { var a = el("a", "tc-bouton" + (second ? " tc-bouton--secondaire" : ""), texte); a.href = href; actions.appendChild(a); }
        function refaire(second) {
          var x = el("button", "tc-bouton" + (second ? " tc-bouton--secondaire" : ""), "Refaire la leçon"); x.type = "button";
          x.addEventListener("click", function () { lance = false; montrer(0, true); }); actions.appendChild(x);
        }
        if (r.score >= 80) {
          if (suite) lien("Leçon suivante\u00a0: " + zone.getAttribute("data-suite-titre"), suite);
          else lien("Toutes les leçons", zone.getAttribute("data-accueil"));
          refaire(true);
        } else { refaire(false); if (suite) lien("Continuer quand même", suite, true); }
        b.appendChild(actions); carte.appendChild(b); h.focus({ preventScroll: true });
      }
    });
  }
  montrer(0, false);
})();
