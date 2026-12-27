/* Formulaire « Proposer une photo » : position depuis la photo, la carte ou le téléphone, puis envoi réduit. */
(function () {
  "use strict";
  var form = document.getElementById("gal-form");
  if (!form || !window.K24Envoi) return;

  var config = JSON.parse(document.getElementById("gal-config").textContent);
  var champPhoto = form.elements.photo;
  var apercu = document.getElementById("gal-apercu");
  var infoPos = document.getElementById("gal-info-position");
  var boutonGps = document.getElementById("gal-gps");
  var boutonEnvoyer = document.getElementById("gal-envoyer");
  var barre = document.getElementById("gal-progression");
  var message = document.getElementById("gal-message");
  var meta = {};
  var carte = null, repere = null;

  function info(texte) { infoPos.textContent = texte; }

  function placer(lat, lng, source, precision) {
    meta.latitude = Math.round(lat * 1e6) / 1e6;
    meta.longitude = Math.round(lng * 1e6) / 1e6;
    meta.source_position = source;
    meta.precision_m = precision === undefined ? "" : Math.round(precision);
    K24Envoi.remplir(form, meta);
    if (!carte) return;
    if (repere) repere.setLatLng([lat, lng]);
    else {
      repere = L.marker([lat, lng], { draggable: true, autoPan: true, title: "Lieu de la photo",
        icon: L.divIcon({ html: "<span></span>", className: "gal-point gal-point--actif", iconSize: [24, 24] }) }).addTo(carte);
      repere.on("dragend", function () {
        var p = repere.getLatLng();
        placer(p.lat, p.lng, "carte");
        info("Lieu déplacé sur la carte.");
      });
    }
    carte.setView([lat, lng], Math.max(carte.getZoom(), 15));
  }

  if (window.L && document.getElementById("gal-carte-choix")) {
    carte = L.map("gal-carte-choix", { scrollWheelZoom: false, maxZoom: 19 }).setView([config.centre.lat, config.centre.lng], 12);
    L.tileLayer(config.tuiles, { attribution: config.attribution, maxZoom: 19, referrerPolicy: "strict-origin-when-cross-origin" }).addTo(carte);
    carte.on("click", function (e) {
      placer(e.latlng.lat, e.latlng.lng, "carte");
      info("Lieu placé sur la carte. Vous pouvez déplacer le repère.");
    });
    document.getElementById("gal-carte-bloc").hidden = false;
  }

  if (boutonGps && navigator.geolocation) {
    boutonGps.hidden = false;
    boutonGps.addEventListener("click", function () {
      info("Recherche de votre position…");
      navigator.geolocation.getCurrentPosition(function (p) {
        placer(p.coords.latitude, p.coords.longitude, "appareil", p.coords.accuracy);
        info("Position du téléphone utilisée (précision ~" + Math.round(p.coords.accuracy) + " m). Vérifiez-la sur la carte.");
      }, function () {
        info("Position indisponible (refusée ou introuvable). Touchez la carte pour placer le lieu.");
      }, { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 });
    });
  }

  champPhoto.addEventListener("change", function () {
    var f = champPhoto.files[0];
    meta = {};
    K24Envoi.remplir(form, meta);
    if (repere && carte) { carte.removeLayer(repere); repere = null; }
    if (!f) return;
    if (apercu) {
      apercu.hidden = true;
      apercu.onload = function () { apercu.hidden = false; };
      apercu.onerror = function () { apercu.hidden = true; };
      apercu.src = URL.createObjectURL(f);
    }
    info("Lecture de la photo…");
    K24Envoi.lireMeta(f).then(function (m) {
      if (m.prise_le) { meta.prise_le = m.prise_le; K24Envoi.remplir(form, meta); }
      if (m.latitude !== undefined) {
        placer(m.latitude, m.longitude, "exif", m.precision_m);
        info("Position trouvée dans la photo. Vérifiez-la sur la carte.");
      } else {
        info("Pas de position dans la photo (les téléphones la retirent souvent à l'envoi). " +
             "Touchez la carte pour placer le lieu" + (navigator.geolocation ? ", ou utilisez votre position actuelle si vous y êtes." : "."));
      }
    });
  });

  function afficher(texte, ok, suiviUrl) {
    message.hidden = false;
    message.className = "gal-message " + (ok ? "gal-message--ok" : "gal-message--erreur");
    message.textContent = texte;
    if (ok && suiviUrl) {
      message.appendChild(document.createTextNode(" "));
      var a = document.createElement("a");
      a.href = suiviUrl;
      a.textContent = "Suivre cette contribution";
      message.appendChild(a);
    }
    message.scrollIntoView({ block: "nearest" });
  }

  form.addEventListener("submit", function (e) {
    if (!window.FormData || !window.XMLHttpRequest) return;   // envoi classique
    e.preventDefault();
    if (form.reportValidity && !form.reportValidity()) return;
    var original = champPhoto.files[0];
    if (!original) return;
    boutonEnvoyer.disabled = true;
    barre.hidden = false; barre.value = 0;
    afficher("Préparation de la photo…", true);
    K24Envoi.reduire(original).then(function (fichier) {
      var donnees = new FormData(form);
      donnees.set("photo", fichier, fichier.name || original.name);
      afficher("Envoi en cours…", true);
      return K24Envoi.envoyer(form.action || window.location.href, donnees, function (p) { barre.value = p; });
    }).then(function (rep) {
      boutonEnvoyer.disabled = false;
      barre.hidden = true;
      afficher(rep.message, rep.ok, rep.suivi_url);
      if (rep.ok) {
        form.reset(); meta = {}; K24Envoi.remplir(form, meta);
        if (repere && carte) { carte.removeLayer(repere); repere = null; }
        if (apercu) apercu.hidden = true;
        info("");
      }
    });
  });
})();
