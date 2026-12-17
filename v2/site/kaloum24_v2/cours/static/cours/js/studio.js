/* Studio : valider un mot ou une phrase et enregistrer sa voix, une fiche à la fois, au téléphone.
   Le son est converti ici en WAV mono 22 050 Hz, coupé de ses silences : lisible partout, environ 50 Ko par mot. */
(function () {
  "use strict";
  var zone = document.querySelector("[data-studio]"); if (!zone) return;
  var mots = JSON.parse(document.getElementById("mots-json").textContent);
  var base = zone.getAttribute("data-base"), jeton = zone.getAttribute("data-jeton");
  var CADENCE = 22050, CLE = "k24-studio-v1", reglage = {}, ici = 0, micro = null, enreg = null, essai = null, son = null;
  try { reglage = JSON.parse(localStorage.getItem(CLE)) || {}; } catch (e) { reglage = {}; }
  reglage.nom = reglage.nom || zone.getAttribute("data-locuteur") || "";

  function el(nom, classe, texte) { var e = document.createElement(nom); if (classe) e.className = classe; if (texte !== undefined) e.textContent = texte; return e; }
  function bouton(texte, classe, action) { var b = el("button", classe, texte); b.type = "button"; b.addEventListener("click", action); return b; }
  function garder() { try { localStorage.setItem(CLE, JSON.stringify(reglage)); } catch (e) { /* rien */ } }
  function fait(m) { return m.statut === "valide" && m.son; }
  function phrase(m) { return m.nature === "phrase"; }
  function ecouter(url) { if (son) son.pause(); son = new Audio(url); son.play().catch(function () { message("Lecture impossible sur cet appareil.", true); }); }

  function envoyer(url, donnees) {
    donnees.append("csrfmiddlewaretoken", jeton);
    return fetch(url, { method: "POST", body: donnees, credentials: "same-origin", headers: { "X-CSRFToken": jeton } })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) throw new Error(j.erreur || "Le site n'a pas accepté l'envoi (" + r.status + "). Recharge la page.");
        return j; }); }, function () { throw new Error("Pas de réseau. Ton enregistrement est toujours là : réessaie."); });
  }
  function message(texte, erreur) {
    var m = zone.querySelector("[data-message]"); if (!m) return;
    m.textContent = texte || ""; m.className = "co-studio__message" + (erreur ? " est-faux" : "");
  }

  /* --- Son : coupe les silences, équilibre le volume, écrit un WAV --- */
  function preparer(tampon) {
    var x = tampon.getChannelData(0), n = x.length, pas = Math.round(tampon.sampleRate * 0.01), max = 0, i, j;
    for (i = 0; i < n; i++) max = Math.max(max, Math.abs(x[i]));
    if (max < 0.01) throw new Error("Rien n'a été entendu. Rapproche le téléphone et recommence.");
    var niveaux = [];
    for (i = 0; i < n; i += pas) { var s = 0, fin = Math.min(n, i + pas); for (j = i; j < fin; j++) s += x[j] * x[j]; niveaux.push(Math.sqrt(s / (fin - i))); }
    var tries = niveaux.slice().sort(function (a, b) { return a - b; });
    var fond = tries[Math.floor(tries.length * 0.1)], haut = tries[tries.length - 1];
    var seuil = Math.max(fond * 2.5, haut * 0.06), d = 0, f = niveaux.length - 1;
    while (d < f && niveaux[d] < seuil) d++;
    while (f > d && niveaux[f] < seuil) f--;
    /* Les consonnes f, h, ɓ, ɗ du début sont trop faibles pour ce seuil : on remonte tant que l'aigu dépasse le bruit de la pièce (350 ms au plus). */
    var aigus = [];
    for (i = 0; i < n; i += pas) { var q = 0, stop = Math.min(n, i + pas); for (j = i + 1; j < stop; j++) { var ecart = x[j] - x[j - 1]; q += ecart * ecart; } aigus.push(Math.sqrt(q / (stop - i))); }
    var plancher = aigus.slice().sort(function (a, b) { return a - b; })[Math.floor(aigus.length * 0.1)], a = d, calme = 0;
    for (i = d - 1; i >= Math.max(0, d - 35) && calme < 4; i--) { if (aigus[i] > plancher * 2) { a = i; calme = 0; } else calme++; }
    var avant = Math.min(d * pas - Math.round(tampon.sampleRate * 0.12), a * pas - Math.round(tampon.sampleRate * 0.06));
    var debut = Math.max(0, avant), bout = Math.min(n, (f + 1) * pas + Math.round(tampon.sampleRate * 0.15));
    return { x: x.subarray(debut, bout), cadence: tampon.sampleRate, gain: Math.min(0.89 / max, 8) };
  }
  function reechantillonner(p) {
    var C = window.OfflineAudioContext || window.webkitOfflineAudioContext;
    var longueur = Math.ceil(p.x.length * CADENCE / p.cadence), hors = new C(1, longueur, CADENCE);
    var t = hors.createBuffer(1, p.x.length, p.cadence); t.getChannelData(0).set(p.x);
    var source = hors.createBufferSource(), g = hors.createGain(); source.buffer = t; g.gain.value = p.gain;
    source.connect(g); g.connect(hors.destination); source.start();
    return new Promise(function (ok, non) { hors.oncomplete = function (e) { ok(e.renderedBuffer); }; var r = hors.startRendering(); if (r && r.catch) r.catch(non); });
  }
  function wav(tampon) {
    var x = tampon.getChannelData(0), b = new DataView(new ArrayBuffer(44 + x.length * 2)), fondu = Math.round(CADENCE * 0.008);
    function t(o, s) { for (var i = 0; i < s.length; i++) b.setUint8(o + i, s.charCodeAt(i)); }
    t(0, "RIFF"); b.setUint32(4, 36 + x.length * 2, true); t(8, "WAVEfmt "); b.setUint32(16, 16, true); b.setUint16(20, 1, true);
    b.setUint16(22, 1, true); b.setUint32(24, CADENCE, true); b.setUint32(28, CADENCE * 2, true); b.setUint16(32, 2, true);
    b.setUint16(34, 16, true); t(36, "data"); b.setUint32(40, x.length * 2, true);
    for (var i = 0; i < x.length; i++) {
      var v = x[i] * Math.min(1, i / fondu, (x.length - 1 - i) / fondu);
      b.setInt16(44 + i * 2, Math.max(-1, Math.min(1, v)) * 32767, true);
    }
    return new Blob([b], { type: "audio/wav" });
  }
  function convertir(blob) {
    var C = window.AudioContext || window.webkitAudioContext, ctx = new C();
    return blob.arrayBuffer().then(function (a) {
      return new Promise(function (ok, non) { var r = ctx.decodeAudioData(a, ok, non); if (r && r.catch) r.catch(non); });
    }).then(preparer).then(reechantillonner).then(wav).finally(function () { if (ctx.close) ctx.close(); });
  }

  function arreter() { if (enreg && enreg.state === "recording") enreg.stop(); }
  function liberer() { if (micro) { micro.getTracks().forEach(function (t) { t.stop(); }); micro = null; } }
  function demarrer(b) {
    if (enreg && enreg.state === "recording") { arreter(); return; }
    message("");
    if (!navigator.mediaDevices || !window.MediaRecorder) { message("Ce navigateur n'enregistre pas le son. Essaie avec Chrome ou Safari à jour.", true); return; }
    navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 } }).then(function (flux) {
      micro = flux; var morceaux = [];
      enreg = new MediaRecorder(flux);
      enreg.ondataavailable = function (e) { if (e.data.size) morceaux.push(e.data); };
      enreg.onstop = function () {
        liberer(); b.textContent = "Recommencer"; b.classList.remove("est-ici");
        convertir(new Blob(morceaux, { type: enreg.mimeType })).then(function (w) {
          if (essai) URL.revokeObjectURL(essai.url);
          essai = { blob: w, url: URL.createObjectURL(w) }; ecouter(essai.url); actions();
        }).catch(function (e) { message(e.message || "Son illisible. Recommence.", true); });
      };
      enreg.start(); b.textContent = "Arrêter"; b.classList.add("est-ici");
      var celui = enreg; setTimeout(function () { if (enreg === celui) arreter(); }, phrase(mots[ici]) ? 11000 : 5000);
    }).catch(function () { message("Micro refusé. Autorise le micro pour ce site dans les réglages du navigateur.", true); });
  }

  function actions() {
    var a = zone.querySelector("[data-garder]"); if (!a) return; a.textContent = "";
    if (!essai) return;
    a.appendChild(bouton("Réécouter", "tc-bouton tc-bouton--secondaire", function () { ecouter(essai.url); }));
    a.appendChild(bouton("Garder et passer au suivant", "tc-bouton", function (ev) {
      var b = ev.currentTarget, m = mots[ici], d = new FormData();
      d.append("son", essai.blob, "son.wav"); d.append("locuteur", reglage.nom); d.append("consentement", reglage.accord ? "oui" : "");
      b.disabled = true; message("Envoi…");
      envoyer(base + m.id + "/son/", d).then(function (r) { m.statut = r.statut; m.son = r.son; m.remarque = ""; avancer(); })
        .catch(function (e) { b.disabled = false; message(e.message, true); });
    }));
    a.appendChild(el("p", "co-indice", "En gardant, tu confirmes que " + (phrase(mots[ici]) ? "la phrase et sa traduction sont justes." : "le mot et son sens sont justes.")));
  }
  function avancer() {
    for (var k = 1; k <= mots.length; k++) { var i = (ici + k) % mots.length; if (!fait(mots[i])) { ici = i; return dessiner(true); } }
    dessiner(true); message("Tout est enregistré et validé.");
  }
  function avis(valeur, remarque) {
    var m = mots[ici], d = new FormData(); d.append("avis", valeur); if (remarque) d.append("remarque", remarque);
    return envoyer(base + m.id + "/avis/", d).then(function (r) {
      m.statut = r.statut; m.remarque = r.remarque; dessiner();
      if (r.lecons_retirees && r.lecons_retirees.length) message("Leçon repassée en brouillon : " + r.lecons_retirees.join(", ") + ".");
    }).catch(function (e) { message(e.message, true); });
  }

  function accord() {
    zone.textContent = "";
    var f = el("form", "co-accord"), l = el("label", "", "Nom de la personne qui parle"), n = el("input"); n.type = "text"; n.value = reglage.nom; n.required = true; n.maxLength = 120;
    l.appendChild(n); f.appendChild(l);
    var c = el("label", "tc-case"), x = el("input"); x.type = "checkbox"; x.required = true; c.appendChild(x);
    c.appendChild(el("span", "", "Cette personne accepte que sa voix soit diffusée sur Kaloum24.")); f.appendChild(c);
    var b = el("button", "tc-bouton", "Commencer"); f.appendChild(b);
    f.appendChild(el("p", "co-indice", "Choisis un endroit calme. Tiens le téléphone à une main de ta bouche. Dis seulement le mot ou la phrase, normalement."));
    f.addEventListener("submit", function (e) { e.preventDefault(); reglage.nom = n.value.trim(); reglage.accord = true; garder(); dessiner(); });
    zone.appendChild(f);
  }

  function dessiner(haut) {
    if (!reglage.accord || !reglage.nom) return accord();
    if (essai) { URL.revokeObjectURL(essai.url); essai = null; }
    arreter(); zone.textContent = "";
    var m = mots[ici], faits = mots.filter(fait).length;
    if (!m) { zone.appendChild(el("p", "", "Aucun mot dans le cours.")); return; }
    zone.appendChild(el("p", "co-compte", faits + " sur " + mots.length + " prêts. Voix : " + reglage.nom + "."));
    zone.lastChild.appendChild(bouton("Changer", "tc-retirer", function () { reglage.accord = false; accord(); }));

    var carte = el("div", "co-studio__carte");
    carte.appendChild(el("p", "co-indice", m.lecon));
    var f = el("p", "co-mot co-enonce" + (phrase(m) ? " co-enonce--phrase" : "")); f.lang = "ff"; f.innerHTML = m.html; carte.appendChild(f); /* HTML échappé par le serveur */
    carte.appendChild(el("p", "co-sens", m.sens));
    carte.appendChild(el("p", "co-indice", m.source + ", " + m.page));
    var etat = m.statut === "valide" ? (m.son ? "Validé et enregistré" : "Validé, voix à enregistrer") : m.statut === "a_corriger" ? "À corriger : " + m.remarque : "À valider";
    carte.appendChild(el("p", "co-studio__etat co-studio__etat--" + m.statut, etat));
    if (m.son) carte.appendChild(bouton("Écouter la version gardée", "co-ecouter", function () { ecouter(m.son); }));
    var r = bouton(m.son ? "Enregistrer à nouveau" : "Enregistrer", "co-micro", function () { demarrer(r); }); carte.appendChild(r);
    var g = el("div", "co-studio__actions"); g.setAttribute("data-garder", ""); carte.appendChild(g);
    var msg = el("p", "co-studio__message"); msg.setAttribute("data-message", ""); msg.setAttribute("aria-live", "polite"); carte.appendChild(msg);

    var autres = el("div", "co-studio__autres");
    if (phrase(m)) {
      /* Une phrase écrite pour le cours se corrige ici même : le texte corrigé est validé, l'ancienne voix est retirée. */
      var dc = el("details"), fc = el("form", "co-corriger");
      dc.appendChild(el("summary", "", "Corriger la phrase"));
      var lf = el("label", "", "En pular"), cf = el("textarea"), ls = el("label", "", "En français"), cs = el("textarea");
      cf.rows = 2; cf.value = m.forme; cf.lang = "ff"; cf.className = "co-mot"; cf.spellcheck = false; cf.autocapitalize = "none"; cf.setAttribute("autocorrect", "off"); cf.required = true; cf.maxLength = 200;
      cs.rows = 2; cs.value = m.sens; cs.required = true; cs.maxLength = 250;
      lf.appendChild(cf); ls.appendChild(cs); fc.appendChild(lf);
      var touches = el("div", "co-touches");
      ["ɓ", "ɗ", "ƴ", "ŋ", "ñ", "'"].forEach(function (c) {
        touches.appendChild(bouton(c, "", function () {
          var a = cf.selectionStart, z = cf.selectionEnd; cf.value = cf.value.slice(0, a) + c + cf.value.slice(z); cf.focus(); cf.setSelectionRange(a + 1, a + 1);
        }));
      });
      fc.appendChild(touches); fc.appendChild(ls); fc.appendChild(el("button", "tc-bouton", "Garder ma correction"));
      fc.addEventListener("submit", function (e) {
        e.preventDefault(); var envoi = new FormData(); envoi.append("avis", "corrige"); envoi.append("forme", cf.value); envoi.append("sens", cs.value);
        envoyer(base + m.id + "/avis/", envoi).then(function (r) {
          m.statut = r.statut; m.remarque = ""; m.forme = r.mot.forme; m.html = r.mot.html; m.sens = r.mot.sens; m.son = r.mot.son;
          dessiner(); message("Corrigé. Il reste à enregistrer la voix.");
        }).catch(function (x) { message(x.message, true); });
      });
      dc.appendChild(fc); autres.appendChild(dc);
    }
    if (m.statut !== "valide") autres.appendChild(bouton((phrase(m) ? "La phrase est juste" : "Le mot est juste") + ", j'enregistrerai plus tard", "tc-retirer", function () { avis("valide"); }));
    var d = el("details"), s = el("summary", "", "Il y a une erreur"), t = el("textarea"); t.setAttribute("aria-label", "Ce qui ne va pas"); t.rows = 2; t.value = m.remarque || "";
    d.appendChild(s); d.appendChild(t); d.appendChild(bouton("Signaler", "tc-bouton tc-bouton--secondaire", function () { avis("a_corriger", t.value.trim()); })); autres.appendChild(d);
    carte.appendChild(autres); zone.appendChild(carte);

    var nav = el("p", "co-studio__nav");
    nav.appendChild(bouton("Précédent", "tc-bouton tc-bouton--secondaire", function () { ici = (ici + mots.length - 1) % mots.length; dessiner(); }));
    nav.appendChild(bouton("Suivant", "tc-bouton tc-bouton--secondaire", function () { ici = (ici + 1) % mots.length; dessiner(); }));
    zone.appendChild(nav);
    /* Une liste par leçon ; seule la leçon en cours est ouverte. */
    var liste = null, titre = null, groupe = null;
    mots.forEach(function (x, i) {
      if (x.lecon !== titre) {
        titre = x.lecon; var ceux = mots.filter(function (y) { return y.lecon === titre; });
        groupe = el("details", "co-studio__groupe"); groupe.open = m.lecon === titre;
        groupe.appendChild(el("summary", "", titre + "\u00a0: " + ceux.filter(fait).length + " sur " + ceux.length));
        liste = el("ol", "co-studio__liste"); groupe.appendChild(liste); zone.appendChild(groupe);
      }
      var li = el("li"), b = bouton(x.forme, (i === ici ? "est-ici " : "") + (fait(x) ? "est-fait" : x.statut === "a_corriger" ? "est-faux" : ""), function () { ici = i; dessiner(true); });
      b.lang = "ff"; b.appendChild(el("span", "co-cache", fait(x) ? " (prêt)" : x.statut === "a_corriger" ? " (à corriger)" : " (à faire)")); li.appendChild(b); liste.appendChild(li);
    });
    if (haut) zone.scrollIntoView({ block: "start" });
  }
  var premier = mots.findIndex(function (m) { return !fait(m); }); ici = premier < 0 ? 0 : premier;
  dessiner();
})();
