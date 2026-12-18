/* Outils communs au Studio et à la relecture : envoi au site, boutons, correction d'un texte sur place. */
window.K24Equipe = (function () {
  "use strict";
  function el(nom, classe, texte) { var e = document.createElement(nom); if (classe) e.className = classe; if (texte !== undefined) e.textContent = texte; return e; }
  function bouton(texte, classe, action) { var b = el("button", classe, texte); b.type = "button"; b.addEventListener("click", action); return b; }
  function envoyer(url, donnees, jeton) {
    donnees.append("csrfmiddlewaretoken", jeton);
    return fetch(url, { method: "POST", body: donnees, credentials: "same-origin", headers: { "X-CSRFToken": jeton } })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) throw new Error(j.erreur || "Le site n'a pas accepté l'envoi (" + r.status + "). Recharge la page.");
        return j; }); }, function () { throw new Error("Pas de réseau. Rien n'est perdu : réessaie."); });
  }
  function touches(champ) {
    var t = el("div", "co-touches");
    ["ɓ", "ɗ", "ƴ", "ŋ", "ñ", "'"].forEach(function (c) {
      var b = bouton(c, "", function () {
        var a = champ.selectionStart, z = champ.selectionEnd;
        champ.value = champ.value.slice(0, a) + c + champ.value.slice(z); champ.focus(); champ.setSelectionRange(a + 1, a + 1);
      });
      b.lang = "ff"; b.setAttribute("aria-label", c === "'" ? "apostrophe" : "lettre " + c); t.appendChild(b);
    });
    return t;
  }
  /* Une phrase se réécrit en entier. Un mot garde sa forme, liée à la page du livre : seul son sens se corrige ici. */
  function correction(m, garder) {
    var f = el("form", "co-corriger"), ls = el("label", "", "En français"), cs = el("textarea"), cf = null;
    cs.rows = 2; cs.value = m.sens; cs.required = true; cs.maxLength = 250; ls.appendChild(cs);
    if (m.nature === "phrase") {
      var lf = el("label", "", "En pular"); cf = el("textarea", "co-mot");
      cf.rows = 2; cf.value = m.forme; cf.lang = "ff"; cf.spellcheck = false; cf.autocapitalize = "none"; cf.setAttribute("autocorrect", "off"); cf.required = true; cf.maxLength = 200;
      lf.appendChild(cf); f.appendChild(lf); f.appendChild(touches(cf));
    }
    f.appendChild(ls); f.appendChild(el("button", "tc-bouton", "Garder ma correction"));
    f.addEventListener("submit", function (e) {
      e.preventDefault(); var d = new FormData(); d.append("avis", "corrige"); d.append("forme", cf ? cf.value : m.forme); d.append("sens", cs.value); garder(d);
    });
    return f;
  }
  return { el: el, bouton: bouton, envoyer: envoyer, correction: correction };
})();
