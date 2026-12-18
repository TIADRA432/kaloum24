/* Relecture d'une leçon : tout se lit d'un trait, une touche par ligne, le reste validé ensemble à la fin. */
(function () {
  "use strict";
  var zone = document.querySelector("[data-relire]"), E = window.K24Equipe, el = E.el, bouton = E.bouton; if (!zone) return;
  var mots = JSON.parse(document.getElementById("mots-json").textContent);
  var base = zone.getAttribute("data-base"), jeton = zone.getAttribute("data-jeton"), compte = el("p", "co-compte"), fin = el("div", "co-relire__fin"), sur = false;
  compte.setAttribute("aria-live", "polite");

  function reste() { return mots.filter(function (m) { return m.statut === "a_valider"; }); }
  function bilan(message, erreur) {
    var r = reste().length, f = mots.filter(function (m) { return m.statut === "a_corriger"; }).length;
    compte.textContent = (mots.length - r - f) + " sur " + mots.length + " validés" + (f ? ", " + f + " à corriger" : "") + ".";
    fin.textContent = "";
    if (message) fin.appendChild(el("p", "co-studio__message" + (erreur ? " est-faux" : ""), message));
    if (r) {
      var b = bouton(sur ? "Oui, j'ai tout lu : valider les " + r : "Tout le reste est juste (" + r + ")", "tc-bouton", function () {
        if (!sur) { sur = true; return bilan(); }
        var d = new FormData(); reste().forEach(function (m) { d.append("mots", m.id); }); b.disabled = true;
        E.envoyer(zone.getAttribute("data-tout"), d, jeton).then(function (rep) {
          mots.forEach(function (m) { if (rep.valides.indexOf(m.id) >= 0) { m.statut = "valide"; rendre(m); } }); sur = false; bilan();
        }).catch(function (x) { sur = false; bilan(x.message, true); });
      });
      fin.appendChild(b);
      if (sur) fin.appendChild(bouton("Non, je continue à lire", "tc-retirer", function () { sur = false; bilan(); }));
    } else if (!f) fin.appendChild(el("p", "", "Cette leçon est validée. Il reste à enregistrer les voix, puis à la publier dans l'administration."));
  }
  function avis(m, d) {
    return E.envoyer(base + m.id + "/avis/", d, jeton).then(function (r) {
      m.statut = r.statut; m.remarque = r.remarque; if (r.mot) { m.forme = r.mot.forme; m.html = r.mot.html; m.sens = r.mot.sens; }
      rendre(m); bilan(r.lecons_retirees && r.lecons_retirees.length ? "Leçon repassée en brouillon : " + r.lecons_retirees.join(", ") + "." : "");
    });
  }
  function rendre(m) {
    var li = m.li; li.textContent = ""; li.className = "co-fiche co-fiche--" + m.statut;
    var t = el("p", "co-mot"); t.lang = "ff"; t.innerHTML = m.html; li.appendChild(t); /* HTML échappé par le serveur */
    li.appendChild(el("p", "co-sens", m.sens));
    var s = el("p", "co-indice", m.page); if (/forme construite/.test(m.page)) s.className += " co-fiche__alerte"; li.appendChild(s);
    if (m.remarque) li.appendChild(el("p", "co-fiche__remarque", "Ta remarque : " + m.remarque));
    var a = el("div", "co-fiche__actions"), erreur = el("p", "co-studio__message est-faux"); erreur.hidden = true;
    function rate(x) { erreur.textContent = x.message; erreur.hidden = false; }
    if (m.statut === "valide") a.appendChild(el("span", "co-fiche__etat", "Validé"));
    else a.appendChild(bouton("Juste", "tc-bouton", function () { var d = new FormData(); d.append("avis", "valide"); avis(m, d).catch(rate); }));
    var ouvrir = bouton("Corriger", "tc-bouton tc-bouton--secondaire", function () {
      var ouvert = li.querySelector(".co-corriger"); if (ouvert) { ouvert.parentNode.remove(); return; }
      var boite = el("div"); boite.appendChild(E.correction(m, function (d) { avis(m, d).catch(rate); }));
      if (m.nature !== "phrase") { /* la forme d'un mot vient d'un livre : on la signale, on ne la réécrit pas */
        var f = el("form", "co-corriger"), l = el("label", "", "Ou dis ce qui ne va pas dans le mot lui-même"), r = el("textarea"); r.rows = 2; r.required = true; l.appendChild(r); f.appendChild(l);
        f.appendChild(el("button", "tc-bouton tc-bouton--secondaire", "Signaler"));
        f.addEventListener("submit", function (e) { e.preventDefault(); var d = new FormData(); d.append("avis", "a_corriger"); d.append("remarque", r.value); avis(m, d).catch(rate); });
        boite.appendChild(f);
      }
      li.appendChild(boite); boite.querySelector("textarea").focus();
    });
    a.appendChild(ouvrir); li.appendChild(a); li.appendChild(erreur);
  }
  var liste = el("ol", "co-relire"); zone.appendChild(compte);
  mots.forEach(function (m) { m.li = el("li"); liste.appendChild(m.li); rendre(m); });
  zone.appendChild(liste); zone.appendChild(fin); bilan();
})();
