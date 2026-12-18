/* Révision : les mots dus aujourd'hui, tour à tour mot → sens et sens → mot. */
(function () {
  "use strict";
  var P = window.K24Cours, J = window.K24Jeu, el = J.el;
  var zone = document.querySelector("[data-revision]"); if (!zone) return;
  var mots = JSON.parse(document.getElementById("mots-json").textContent), parId = {};
  mots.forEach(function (m) { parId[m.id] = m; });
  function accueil() { var p = el("p"), a = el("a", "tc-bouton", "Toutes les leçons"); a.href = zone.getAttribute("data-accueil"); p.appendChild(a); return p; }

  var dus = P.motsDus().map(function (id) { return parId[id]; }).filter(Boolean);
  if (!dus.length) {
    var quand = P.prochaine(), texte = "Rien à réviser aujourd'hui.";
    if (quand) texte += " Prochaine révision le " + new Date(quand).toLocaleDateString("fr-FR", { day: "numeric", month: "long" }) + ".";
    else texte += " Termine une leçon : ses mots reviendront ici.";
    zone.appendChild(el("p", "", texte)); zone.appendChild(accueil()); return;
  }
  var exercices = J.melanger(dus).slice(0, 20).map(function (m, i) {
    var sens = i % 2 === 0;
    var autres = J.melanger(mots.filter(function (x) { return x.id !== m.id && x.sens !== m.sens && x.nature === m.nature; })).slice(0, 3);
    var phrase = m.nature === "phrase";
    return { id: "r" + m.id, type: sens ? "sens" : "mot", consigne: sens ? "Que veut dire " + (phrase ? "cette phrase" : "ce mot") + "\u00a0?" : phrase ? "Comment le dis-tu en pular\u00a0?" : "Quel mot correspond à ce sens\u00a0?",
      mot: m, explication: m.forme + "\u00a0: " + m.sens + ".", juste: String(m.id),
      choix: [m].concat(autres).map(function (x) { return { v: String(x.id), t: sens ? x.sens : x.forme, ff: !sens }; }) };
  });
  var jauge = el("p", "co-compte"), carte = el("div"); zone.appendChild(jauge); zone.appendChild(carte);
  J.lancer(carte, exercices, {
    avancer: function (f, t) { jauge.textContent = f < t ? "Mot " + (f + 1) + " sur " + t : "On reprend tes erreurs"; },
    noter: function (id, juste, premier) { if (premier) P.noterMot(id, juste); },
    fin: function (r) {
      jauge.textContent = ""; carte.textContent = "";
      var b = el("div", "co-bilan"), h = el("p", "co-bilan__score", r.justes + " sur " + r.total); h.tabIndex = -1; b.appendChild(h);
      b.appendChild(el("p", "", "Les mots justes reviendront plus tard. Les autres, demain.")); b.appendChild(accueil());
      carte.appendChild(b); h.focus();
    }
  });
})();
