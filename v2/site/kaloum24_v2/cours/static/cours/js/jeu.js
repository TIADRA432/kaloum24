/* Déroule une suite d'exercices : une question à la fois, réponse expliquée, erreurs reposées à la fin. */
window.K24Jeu = (function () {
  "use strict";
  var LETTRES = ["ɓ", "ɗ", "ƴ", "ŋ", "ñ", "'"];
  var NUS = { "ɓ": "b", "ɗ": "d", "ƴ": "y", "ŋ": "n", "ñ": "n" };
  var lecteur = null;

  function el(nom, classe, texte) {
    var e = document.createElement(nom);
    if (classe) e.className = classe;
    if (texte !== undefined) e.textContent = texte;
    return e;
  }
  function melanger(t) {
    t = t.slice();
    for (var i = t.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)), x = t[i]; t[i] = t[j]; t[j] = x; }
    return t;
  }
  function jouer(url, ensuite) {
    if (!url) return;
    if (lecteur) { lecteur.onended = null; lecteur.pause(); }
    lecteur = new Audio(url);
    if (ensuite) { lecteur.onended = ensuite; lecteur.onerror = ensuite; }
    lecteur.play().catch(function () { /* lecture refusée avant un geste : le bouton reste là */ });
  }
  function normaliser(t) {
    return (t || "").normalize("NFC").toLowerCase().replace(/[’ʼ‘`]/g, "'").replace(/[.,;:!?…«»"]/g, " ").replace(/\s+/g, " ").trim();
  }
  function sansCrochets(t) { return t.replace(/[ɓɗƴŋñ]/g, function (c) { return NUS[c]; }); }
  function sansDurees(t) { return t.replace(/([aeiou])\1/g, "$1"); }
  /* Dit ce qui cloche dans un mot écrit à la main, pour que l'erreur serve. */
  function diagnostic(saisi, attendu) {
    if (!saisi) return "";
    if (sansCrochets(saisi) === sansCrochets(attendu)) return "Presque. Regarde les lettres à crochet.";
    if (saisi.replace(/'/g, "") === attendu.replace(/'/g, "")) return "Presque. Regarde l'apostrophe.";
    if (sansDurees(saisi) === sansDurees(attendu)) return "Presque. Regarde la longueur des voyelles.";
    return "";
  }

  function boutonSon(url, mot) {
    var b = el("button", "co-ecouter", "Écouter"); b.type = "button"; b.setAttribute("data-son", url);
    b.appendChild(el("span", "co-cache", " " + mot)); return b;
  }

  function lancer(zone, exercices, options) {
    var file = exercices.slice(), total = file.length, faits = 0, justes = 0, reprises = {};

    function question() {
      if (!file.length) return options.fin({ total: total, justes: justes, score: total ? Math.round(justes * 100 / total) : 0 });
      var ex = file.shift(), carte = el("div", "co-question"), verdict = el("div", "co-verdict");
      verdict.setAttribute("aria-live", "polite");
      zone.textContent = "";
      options.avancer(faits, total);
      var consigne = el("p", "co-consigne", ex.consigne); consigne.tabIndex = -1; carte.appendChild(consigne);

      var taille = ex.mot.nature === "phrase" ? " co-enonce--phrase" : "";
      if (ex.type === "sens" || ex.type === "reponse") {
        var dit = ex.type === "sens" ? ex.mot : ex.entendu;
        var m = el("p", "co-enonce co-mot" + (dit.nature === "phrase" ? " co-enonce--phrase" : "")); m.lang = "ff"; m.textContent = dit.forme; carte.appendChild(m);
        if (dit.son) carte.appendChild(boutonSon(dit.son, dit.forme));
      } else if (ex.type === "oreille") {
        carte.appendChild(boutonSon(ex.mot.son, ""));
        carte.lastChild.classList.add("co-ecouter--grand");
      } else if (ex.type === "trou") {
        var t = el("p", "co-enonce co-mot" + taille); t.lang = "ff"; t.innerHTML = ex.trou; carte.appendChild(t); /* HTML produit et échappé par le serveur */
        carte.appendChild(el("p", "co-indice", ex.mot.sens));
      } else {
        carte.appendChild(el("p", "co-enonce co-enonce--fr", ex.mot.sens));
      }

      var premier = !reprises[ex.id];
      function corriger(juste, saisi) {
        options.noter(ex.mot.id, juste, premier);
        if (premier) { faits++; if (juste) justes++; }
        if (!juste && premier) { reprises[ex.id] = true; file.push(ex); }
        verdict.className = "co-verdict " + (juste ? "co-verdict--juste" : "co-verdict--faux");
        var ligne = el("p", "co-verdict__mot");
        ligne.appendChild(el("strong", "", juste ? "Juste." : "Non."));
        var bon = el("span", "co-mot"); bon.lang = "ff"; bon.innerHTML = " " + ex.mot.html; ligne.appendChild(bon);
        if (ex.mot.son) ligne.appendChild(boutonSon(ex.mot.son, ex.mot.forme));
        verdict.appendChild(ligne);
        var d = !juste && ex.type === "ecrire" ? diagnostic(saisi, normaliser(ex.juste)) : "";
        if (d) verdict.appendChild(el("p", "", d));
        if (ex.explication) verdict.appendChild(el("p", "", ex.explication));
        else if (ex.type === "ordre") verdict.appendChild(el("p", "", ex.mot.sens));
        if (!juste && premier) verdict.appendChild(el("p", "co-indice", "On y revient à la fin."));
        var suite = el("button", "tc-bouton", file.length ? "Question suivante" : "Voir le résultat"); suite.type = "button";
        suite.addEventListener("click", question); verdict.appendChild(suite);
        suite.focus({ preventScroll: true });
        verdict.scrollIntoView({ block: "nearest" });
      }

      if (ex.type === "ecrire") {
        var f = el("form", "co-ecrire"), champ = el("input");
        champ.type = "text"; champ.lang = "ff"; champ.autocomplete = "off"; champ.autocapitalize = "none"; champ.spellcheck = false;
        champ.setAttribute("autocorrect", "off"); champ.setAttribute("aria-label", "Ta réponse");
        var touches = el("div", "co-touches");
        LETTRES.forEach(function (c) {
          var b = el("button", "", c); b.type = "button"; b.lang = "ff"; b.setAttribute("aria-label", c === "'" ? "apostrophe" : "lettre " + c);
          b.addEventListener("click", function () {
            var d = champ.selectionStart, g = champ.selectionEnd;
            champ.value = champ.value.slice(0, d) + c + champ.value.slice(g);
            champ.focus(); champ.setSelectionRange(d + 1, d + 1);
          });
          touches.appendChild(b);
        });
        var ok = el("button", "tc-bouton", "Vérifier");
        f.appendChild(champ); f.appendChild(touches); f.appendChild(ok);
        f.addEventListener("submit", function (e) {
          e.preventDefault(); if (champ.disabled) return;
          var v = normaliser(champ.value); if (!v) { champ.focus(); return; }
          champ.disabled = true; ok.hidden = true; touches.hidden = true;
          var j = v === normaliser(ex.juste); champ.classList.add(j ? "est-juste" : "est-faux");
          corriger(j, v);
        });
        carte.appendChild(f);
      } else if (ex.type === "ordre") {
        /* On touche les mots un à un ; toucher un mot déjà posé le reprend. */
        var pose = el("div", "co-ordre__pose"), reserve = el("div", "co-ordre__reserve"), pris = [];
        pose.setAttribute("aria-label", "Ta phrase"); pose.setAttribute("role", "group");
        reserve.setAttribute("aria-label", "Mots à placer"); reserve.setAttribute("role", "group");
        var verifier = el("button", "tc-bouton", "Vérifier"); verifier.type = "button"; verifier.disabled = true;
        var brasse = melanger(ex.jetons); if (brasse.join(" ") === ex.juste) brasse.reverse();
        brasse.forEach(function (texte) {
          var b = el("button", "co-mot", texte); b.type = "button"; b.lang = "ff";
          b.addEventListener("click", function () {
            var k = pris.indexOf(b);
            if (k < 0) { pris.push(b); pose.appendChild(b); } else { pris.splice(k, 1); reserve.appendChild(b); }
            verifier.disabled = pris.length !== ex.jetons.length;
          });
          reserve.appendChild(b);
        });
        verifier.addEventListener("click", function () {
          var j = normaliser(pris.map(function (b) { return b.textContent; }).join(" ")) === normaliser(ex.juste);
          pris.forEach(function (b) { b.disabled = true; }); verifier.hidden = true; pose.classList.add(j ? "est-juste" : "est-faux");
          corriger(j);
        });
        carte.appendChild(pose); carte.appendChild(reserve); carte.appendChild(verifier);
      } else {
        var liste = el("div", "co-choix");
        melanger(ex.choix).forEach(function (c) {
          var b = el("button", c.ff || ex.type === "trou" ? "co-mot" : "", c.t); b.type = "button"; b.dataset.v = c.v;
          if (c.ff || ex.type === "trou") b.lang = "ff";
          b.addEventListener("click", function () {
            liste.querySelectorAll("button").forEach(function (x) {
              x.disabled = true; if (x.dataset.v === ex.juste) x.classList.add("est-juste");
            });
            var j = c.v === ex.juste; if (!j) b.classList.add("est-faux");
            corriger(j);
          });
          liste.appendChild(b);
        });
        carte.appendChild(liste);
      }
      carte.appendChild(verdict); zone.appendChild(carte);
      if (zone.dataset.actif) consigne.focus({ preventScroll: true });
      if (ex.type === "oreille" && zone.dataset.actif) jouer(ex.mot.son);
      zone.dataset.actif = "1";
    }
    question();
  }

  document.addEventListener("click", function (ev) {
    var b = ev.target.closest("[data-son]"); if (b) jouer(b.getAttribute("data-son"));
  });
  return { lancer: lancer, el: el, melanger: melanger, jouer: jouer, boutonSon: boutonSon };
})();
