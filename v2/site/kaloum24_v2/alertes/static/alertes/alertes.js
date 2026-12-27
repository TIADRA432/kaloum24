/* Notre question d'abord, celle du navigateur seulement après un « oui ». */
(function () {
  var bloc = document.querySelector("[data-alertes]");
  if (!bloc) return;
  var carte = bloc.dataset.alertes === "carte";
  var message = bloc.querySelector("[data-alertes-message]");
  var oui = bloc.querySelector("[data-alertes-oui]");
  var non = bloc.querySelector("[data-alertes-non]");
  var couper = bloc.querySelector("[data-alertes-couper]");
  var REFUS = "k24-alertes-plus-tard", TRENTE_JOURS = 30 * 24 * 3600 * 1000;

  var iphone = /iphone|ipad|ipod/i.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
  var installe = window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
  var possible = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

  function lire() { try { return Number(localStorage.getItem(REFUS)) || 0; } catch (e) { return 0; } }
  function dire(texte) { message.textContent = texte; }
  function fermer() { bloc.querySelectorAll("fieldset, [data-alertes-oui], [data-alertes-couper]").forEach(function (e) { e.hidden = true; }); }

  function octets(cle) {
    var b = atob(cle.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - cle.length % 4) % 4));
    return Uint8Array.from(b, function (c) { return c.charCodeAt(0); });
  }
  function envoyer(url, corps) {
    return fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corps) })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); });
  }
  /* Un abonnement pris avec d'anciennes clés ne reçoit plus rien. */
  function perime(a) {
    var k = a.options && a.options.applicationServerKey;
    return !!(k && bloc.dataset.cle && String(new Uint8Array(k)) !== String(octets(bloc.dataset.cle)));
  }
  function abonnement() {
    return navigator.serviceWorker.ready.then(function (reg) { return reg.pushManager.getSubscription(); });
  }

  if (!possible) {
    if (iphone && !installe) {
      dire("Sur iPhone : touchez « Partager », puis « Sur l'écran d'accueil », et ouvrez Kaloum24 depuis la nouvelle icône.");
    } else {
      if (carte) return;
      dire("Ce navigateur ne permet pas les alertes. Essayez avec Chrome, Firefox ou Safari, hors des applications comme Facebook.");
    }
    fermer();
    if (carte && Date.now() - lire() < TRENTE_JOURS) return;
    bloc.hidden = false;
  } else if (Notification.permission === "denied") {
    if (carte) return;
    dire("Les notifications sont bloquées pour ce site. Vous pouvez les réautoriser dans les réglages du navigateur.");
    fermer();
  } else if (carte) {
    abonnement().then(function (a) { if ((!a || perime(a)) && Date.now() - lire() >= TRENTE_JOURS) bloc.hidden = false; });
  } else {
    abonnement().then(function (a) {
      if (!a) return;
      couper.hidden = false;
      if (perime(a)) { dire("Réactivez les alertes avec le bouton ci-dessous."); return; }
      /* Renvoie l'abonnement sans toucher au choix : on récupère les rubriques cochées. */
      return envoyer("/alertes/abonner/", a.toJSON()).then(function (r) {
        bloc.querySelectorAll("[name=rubrique]").forEach(function (c) { c.checked = r.rubriques.indexOf(c.value) !== -1; });
      });
    }).catch(function () {});
  }

  if (non) non.addEventListener("click", function () {
    try { localStorage.setItem(REFUS, String(Date.now())); } catch (e) { /* navigation privée */ }
    bloc.hidden = true;
  });

  if (!bloc.dataset.cle) {  /* envoi coupé : il reste seulement la sortie */
    dire("Les alertes sont suspendues pour le moment.");
    bloc.querySelectorAll("fieldset, [data-alertes-oui]").forEach(function (e) { e.hidden = true; });
  }

  oui.addEventListener("click", function () {
    oui.disabled = true;
    /* La demande du navigateur doit suivre directement le geste (exigé par Safari). */
    Notification.requestPermission().then(function (reponse) {
      if (reponse !== "granted") { dire("Pas de problème : aucune alerte ne sera envoyée."); return; }
      return navigator.serviceWorker.ready.then(function (reg) {
        return reg.pushManager.getSubscription().then(function (a) {
          if (a && !perime(a)) return a;
          return Promise.resolve(a && a.unsubscribe()).then(function () {
            return reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: octets(bloc.dataset.cle) });
          });
        });
      }).then(function (a) {
        var corps = a.toJSON();
        if (!carte) corps.rubriques = Array.from(bloc.querySelectorAll("[name=rubrique]:checked"), function (c) { return c.value; });
        return envoyer("/alertes/abonner/", corps);
      }).then(function () {
        dire("C'est enregistré. Vous serez prévenu sur cet appareil.");
        if (carte) oui.hidden = true; else couper.hidden = false;
        if (non) non.hidden = true;
      });
    }).catch(function () {
      dire("L'abonnement n'a pas abouti. Réessayez plus tard.");
    }).then(function () { oui.disabled = false; });
  });

  if (couper) couper.addEventListener("click", function () {
    abonnement().then(function (a) {
      if (!a) return;
      return envoyer("/alertes/desabonner/", { endpoint: a.endpoint }).then(function () { return a.unsubscribe(); });
    }).then(function () {
      couper.hidden = true;
      dire("Les alertes sont coupées sur cet appareil.");
    }).catch(function () { dire("Cela n'a pas abouti. Réessayez plus tard."); });
  });
})();
