/* Progression et révisions, gardées dans ce navigateur. Rien n'est envoyé au site.
   Paliers de révision : 1, 3, 7 puis 15 jours. Une erreur ramène le mot au premier palier. */
window.K24Cours = (function () {
  "use strict";
  var CLE = "k24-cours-v1", PALIERS = [1, 3, 7, 15], JOUR = 86400000;
  var memoire = null;

  function lire() {
    if (memoire) return memoire;
    try { memoire = JSON.parse(localStorage.getItem(CLE)); } catch (e) { memoire = null; }
    if (!memoire || typeof memoire !== "object") memoire = {};
    memoire.lecons = memoire.lecons || {};
    memoire.mots = memoire.mots || {};
    return memoire;
  }
  function ecrire() {
    try { localStorage.setItem(CLE, JSON.stringify(memoire)); } catch (e) { /* navigation privée : on garde en mémoire */ }
  }
  function minuit(decalage) {
    var d = new Date(); d.setHours(0, 0, 0, 0);
    return d.getTime() + (decalage || 0) * JOUR;
  }

  return {
    lecon: function (slug) { return lire().lecons[slug] || null; },
    finirLecon: function (slug, score) {
      var l = lire().lecons, avant = l[slug] || {};
      l[slug] = { score: score, meilleur: Math.max(score, avant.meilleur || 0), le: Date.now() };
      ecrire();
    },
    /* Après un exercice. `nouveau` : première rencontre du mot dans une leçon. */
    noterMot: function (id, juste) {
      var m = lire().mots, fiche = m[id];
      if (!juste) m[id] = { p: 0, du: minuit(PALIERS[0]) };
      else if (!fiche) m[id] = { p: 1, du: minuit(PALIERS[1]) };
      else if (fiche.du <= Date.now()) {
        if (fiche.p + 1 >= PALIERS.length) m[id] = { p: PALIERS.length, du: Infinity, acquis: true };
        else m[id] = { p: fiche.p + 1, du: minuit(PALIERS[fiche.p + 1]) };
      }
      ecrire();
    },
    motsDus: function () {
      var m = lire().mots, maintenant = Date.now();
      return Object.keys(m).filter(function (id) { return !m[id].acquis && m[id].du !== null && m[id].du <= maintenant; });
    },
    prochaine: function () {
      var m = lire().mots, dates = Object.keys(m).map(function (id) { return m[id].acquis ? null : m[id].du; })
        .filter(function (d) { return d; });
      return dates.length ? Math.min.apply(null, dates) : null;
    },
    vide: function () { var d = lire(); return !Object.keys(d.lecons).length && !Object.keys(d.mots).length; },
    oublier: function () { memoire = { lecons: {}, mots: {} }; try { localStorage.removeItem(CLE); } catch (e) { /* rien */ } }
  };
})();
