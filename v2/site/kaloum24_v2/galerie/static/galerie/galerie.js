/* Galerie photos : carte (Leaflet + regroupement) couplée à la grille et à la visionneuse (PhotoSwipe).
   - point ou groupe de points → la grille ne montre que ces photos, la photo est mise en avant ;
   - « Voir sur la carte » sous une photo → la carte zoome et ouvre son étiquette ;
   - option « zone visible » → la grille suit la carte ;
   - lien partageable : ?photo=ID.
   Sans JavaScript, la grille rendue par le serveur reste lisible. */
(function () {
  "use strict";

  var src = document.getElementById("gal-donnees");
  var grille = document.getElementById("gal-grille");
  if (!src || !grille) return;

  var photos = JSON.parse(src.textContent).features;
  var config = JSON.parse(document.getElementById("gal-config").textContent);
  var parId = {};
  photos.forEach(function (f) { parId[f.id] = f; });

  var PAS = 24;
  var etat = document.getElementById("gal-etat");
  var boutonTout = document.getElementById("gal-tout");
  var boutonPlus = document.getElementById("gal-plus");
  var caseZone = document.getElementById("gal-zone");
  var carteEl = document.getElementById("gal-carte");
  var calme = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  var liste = photos, affichees = grille.children.length, filtre = null, actif = null;
  var carte = null, groupe = null, marqueurs = {};

  function echap(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function coords(f) {
    if (!f.geometry) return "";
    var lng = f.geometry.coordinates[0], lat = f.geometry.coordinates[1];
    var fmt = function (v, pos, neg) { return Math.abs(v).toFixed(f.properties.approx ? 3 : 4).replace(".", ",") + "° " + (v >= 0 ? pos : neg); };
    return (f.properties.approx ? "≈ " : "") + fmt(lat, "N", "S") + ", " + fmt(lng, "E", "O");
  }

  function carteHtml(f) {
    var p = f.properties;
    var meta = [p.lieu, p.date].filter(Boolean).join(" · ");
    return '<li class="gal-item" data-id="' + f.id + '" id="photo-' + f.id + '"><figure>' +
      '<a class="gal-ouvrir" href="' + echap(p.grande.url) + '" data-id="' + f.id + '"><img src="' + echap(p.vignette.url) +
      '" width="' + p.vignette.l + '" height="' + p.vignette.h + '" loading="lazy" decoding="async" alt="' + echap(p.titre) + '"></a>' +
      '<figcaption><span class="gal-titre">' + echap(p.titre) + "</span>" +
      (meta ? '<span class="gal-meta">' + echap(meta) + "</span>" : "") +
      (p.description ? '<span class="gal-desc">' + echap(p.description) + "</span>" : "") +
      (p.tags.length ? '<span class="gal-tags">' + p.tags.map(function (t) { return "<span>" + echap(t) + "</span>"; }).join("") + "</span>" : "") +
      '<span class="gal-credit">Photo : ' + echap(p.credit) + " (" + echap(p.licence) + ")</span>" +
      (!f.geometry ? '<span class="gal-sans">Position non renseignée</span>'
                   : carte ? '<button type="button" class="gal-voir" data-id="' + f.id + '">Voir sur la carte</button>' : "") +
      "</figcaption></figure></li>";
  }

  function rendre(depuisZero) {
    if (depuisZero) { grille.innerHTML = ""; affichees = 0; }
    var fin = Math.min(liste.length, affichees + PAS);
    grille.insertAdjacentHTML("beforeend", liste.slice(affichees, fin).map(carteHtml).join(""));
    affichees = fin;
    boutonPlus.hidden = affichees >= liste.length;
    if (actif) marquerActif(actif, false);
    majEtat();
  }

  function majEtat() {
    var n = liste.length, s = n > 1 ? "s" : "";
    if (filtre) etat.textContent = n + " photo" + s + " de ce secteur";
    else if (caseZone.checked) etat.textContent = n + " photo" + s + " dans la zone visible";
    else {
      var situees = photos.filter(function (f) { return f.geometry; }).length;
      etat.textContent = n + " photo" + s + (situees !== n ? ", dont " + situees + " sur la carte" : "");
    }
    boutonTout.hidden = !filtre && !caseZone.checked;
  }

  function filtrer() {
    var bornes = carte && caseZone.checked ? carte.getBounds() : null;
    liste = photos.filter(function (f) {
      if (filtre && !filtre.has(f.id)) return false;
      if (bornes) return !!f.geometry && bornes.contains([f.geometry.coordinates[1], f.geometry.coordinates[0]]);
      return true;
    });
    rendre(true);
  }

  function toutAfficher() {
    filtre = null; caseZone.checked = false; filtrer();
  }

  function marquerActif(id, defiler) {
    actif = id;
    Array.prototype.forEach.call(grille.querySelectorAll(".gal-actif"), function (el) { el.classList.remove("gal-actif"); });
    Object.keys(marqueurs).forEach(function (k) {
      var el = marqueurs[k].getElement && marqueurs[k].getElement();
      if (el) el.classList.toggle("gal-point--actif", String(k) === String(id));
    });
    var carteItem = document.getElementById("photo-" + id);
    if (carteItem) {
      carteItem.classList.add("gal-actif");
      if (defiler) carteItem.scrollIntoView({ behavior: calme ? "auto" : "smooth", block: "nearest" });
    }
  }

  // Met en avant une photo : la rend visible dans la grille (quitte à lever un filtre ou à charger plus).
  function selectionner(id, defiler) {
    var i = liste.indexOf(parId[id]);
    if (i === -1) { filtre = null; caseZone.checked = false; liste = photos; i = liste.indexOf(parId[id]); rendre(true); }
    while (affichees <= i) rendre(false);
    marquerActif(id, defiler);
    if (window.history && history.replaceState) history.replaceState(null, "", "?photo=" + id);
  }

  function voirSurCarte(id) {
    var m = marqueurs[id];
    if (!m || !groupe) return;
    carteEl.scrollIntoView({ behavior: calme ? "auto" : "smooth", block: "center" });
    marquerActif(id, false);
    groupe.zoomToShowLayer(m, function () { m.openPopup(); marquerActif(id, false); });
  }

  // ---- Visionneuse ----------------------------------------------------------
  function legendeHtml(f) {
    var p = f.properties;
    var details = [p.lieu, p.date, coords(f)].filter(Boolean).join(" · ");
    return "<strong>" + echap(p.titre) + "</strong>" +
      (p.description ? "<p>" + echap(p.description) + "</p>" : "") +
      (details ? "<small>" + echap(details) + "</small>" : "") +
      (p.tags.length ? "<small>Mots-clés : " + p.tags.map(echap).join(", ") + "</small>" : "") +
      "<small>Photo : " + echap(p.credit) + " (" + echap(p.licence) + ")</small>";
  }

  function ouvrir(id) {
    if (!window.PhotoSwipe) return false;
    var index = liste.indexOf(parId[id]);
    if (index === -1) index = 0;
    var pswp = new window.PhotoSwipe({
      dataSource: liste.map(function (f) {
        return { src: f.properties.grande.url, width: f.properties.grande.l, height: f.properties.grande.h, alt: f.properties.titre, id: f.id };
      }),
      index: index, bgOpacity: 0.94, showHideAnimationType: calme ? "none" : "fade",
      closeTitle: "Fermer", zoomTitle: "Zoomer", arrowPrevTitle: "Précédente", arrowNextTitle: "Suivante",
      errorMsg: "La photo n'a pas pu être chargée.",
    });
    pswp.on("uiRegister", function () {
      pswp.ui.registerElement({
        name: "legende", order: 9, isButton: false, appendTo: "root", html: "",
        onInit: function (el, p) {
          el.className = "pswp__legende";
          p.on("change", function () { el.innerHTML = legendeHtml(parId[p.currSlide.data.id]); });
        },
      });
    });
    pswp.on("change", function () { selectionner(pswp.currSlide.data.id, false); });
    pswp.on("close", function () { marquerActif(pswp.currSlide.data.id, true); });
    pswp.init();
    return true;
  }

  // ---- Carte ------------------------------------------------------------------
  function popupHtml(f) {
    var p = f.properties;
    return '<div class="gal-popup"><img src="' + echap(p.vignette.url) + '" width="' + p.vignette.l + '" height="' + p.vignette.h +
      '" alt=""><strong>' + echap(p.titre) + "</strong><small>" + echap([p.lieu, p.date].filter(Boolean).join(" · ")) +
      "<br>" + echap(coords(f)) + '</small><button type="button" class="gal-popup-ouvrir" data-id="' + f.id + '">Voir la photo</button></div>';
  }

  function initCarte() {
    if (!window.L || !L.markerClusterGroup || !carteEl) return;
    carte = L.map(carteEl, { scrollWheelZoom: false, maxZoom: 19, zoomControl: true });
    L.tileLayer(config.tuiles, {
      attribution: config.attribution, maxZoom: 19, referrerPolicy: "strict-origin-when-cross-origin",
    }).addTo(carte);
    // Molette active seulement après un clic sur la carte (pour ne pas piéger le défilement de la page).
    carte.on("click", function () { carte.scrollWheelZoom.enable(); });
    carte.on("mouseout", function () { carte.scrollWheelZoom.disable(); });

    groupe = L.markerClusterGroup({
      showCoverageOnHover: false, maxClusterRadius: 48, spiderfyOnMaxZoom: true,
      iconCreateFunction: function (c) {
        return L.divIcon({ html: "<span>" + c.getChildCount() + "</span>", className: "gal-groupe", iconSize: [40, 40] });
      },
    });
    var points = [];
    photos.forEach(function (f) {
      if (!f.geometry) return;
      var m = L.marker([f.geometry.coordinates[1], f.geometry.coordinates[0]], {
        icon: L.divIcon({ html: "<span></span>", className: "gal-point", iconSize: [24, 24] }),
        title: f.properties.titre, alt: f.properties.titre, riseOnHover: true,
      });
      m.photoId = f.id;
      m.bindPopup(popupHtml(f), { maxWidth: 240, minWidth: 220 });
      m.on("click", function () { selectionner(f.id, true); });
      marqueurs[f.id] = m;
      points.push(m);
    });
    groupe.addLayers(points);
    carte.addLayer(groupe);
    if (points.length) carte.fitBounds(groupe.getBounds(), { padding: [30, 30], maxZoom: 16 });
    else carte.setView([config.centre.lat, config.centre.lng], 12);

    groupe.on("clusterclick", function (e) {
      filtre = new Set(e.layer.getAllChildMarkers().map(function (m) { return m.photoId; }));
      filtrer();
    });
    carte.on("moveend", function () { if (caseZone.checked) filtrer(); });
    carteEl.addEventListener("click", function (e) {
      var b = e.target.closest(".gal-popup-ouvrir");
      if (b) ouvrir(Number(b.getAttribute("data-id")));
    });
    document.getElementById("gal-zone-label").hidden = false;
  }

  // ---- Événements -------------------------------------------------------------
  grille.addEventListener("click", function (e) {
    var lien = e.target.closest(".gal-ouvrir");
    if (lien) {
      var id = Number(lien.getAttribute("data-id"));
      if (ouvrir(id)) { e.preventDefault(); marquerActif(id, false); }
      return;
    }
    var voir = e.target.closest(".gal-voir");
    if (voir) voirSurCarte(Number(voir.getAttribute("data-id")));
  });
  boutonPlus.addEventListener("click", function () { rendre(false); });
  boutonTout.addEventListener("click", toutAfficher);
  caseZone.addEventListener("change", function () { filtre = null; filtrer(); });

  initCarte();
  // Les boutons « Voir sur la carte » rendus par le serveur ne servent qu'avec la carte.
  if (carte) Array.prototype.forEach.call(grille.querySelectorAll(".gal-voir"), function (b) { b.hidden = false; });
  else Array.prototype.forEach.call(grille.querySelectorAll(".gal-voir"), function (b) { b.remove(); });
  boutonPlus.hidden = affichees >= liste.length;

  var demande = Number(new URLSearchParams(window.location.search).get("photo"));
  if (demande && parId[demande]) {
    selectionner(demande, true);
    if (parId[demande].geometry) voirSurCarte(demande);
  }
})();
