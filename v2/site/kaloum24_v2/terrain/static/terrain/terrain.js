/* Kaloum24 — Carte terrain & formulaire citoyen (Sprint P4). Zéro CDN, échappement XSS strict. */
(function () {
  "use strict";

  function echap(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function arrondir3(v) {
    return (Math.round(Number(v) * 1000) / 1000).toFixed(3);
  }

  function lireJson(id) {
    var el = document.getElementById(id);
    if (!el) return null;
    try { return JSON.parse(el.textContent); } catch (_) { return null; }
  }

  function iconeCategorie(cat, code) {
    var classe = "k24-tr-pin k24-tr-pin--" + echap(cat);
    return L.divIcon({
      className: "",
      html: '<span class="' + classe + '" aria-hidden="true">' + echap(code) + "</span>",
      iconSize: [28, 28],
      iconAnchor: [14, 14],
      popupAnchor: [0, -14],
    });
  }

  /* 1. Carte publique (/terrain/) */
  var carteEl = document.getElementById("k24-tr-carte");
  if (carteEl && window.L) {
    var donnees = lireJson("k24-tr-geojson") || { features: [] };
    var config = lireJson("k24-tr-config") || {
      tuiles: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
      attribution: "© OpenStreetMap",
      centre: { lat: 9.537, lng: -13.678 },
    };

    var carte = L.map("k24-tr-carte", { scrollWheelZoom: false, maxZoom: 18 })
      .setView([config.centre.lat, config.centre.lng], 12);
    L.tileLayer(config.tuiles, {
      attribution: config.attribution,
      maxZoom: 18,
      referrerPolicy: "strict-origin-when-cross-origin",
    }).addTo(carte);

    var couche = typeof L.markerClusterGroup === "function"
      ? L.markerClusterGroup({ maxClusterRadius: 42 })
      : L.layerGroup();

    var points = [];
    (donnees.features || []).forEach(function (f) {
      if (!f.geometry || !f.geometry.coordinates) return;
      var lng = f.geometry.coordinates[0];
      var lat = f.geometry.coordinates[1];
      var p = f.properties || {};
      var popup =
        '<div class="k24-tr-popup">' +
        "<strong>" + echap(p.categorie_libelle) + " — " + echap(p.sous_etat_libelle) + "</strong>" +
        "<span>" + echap(p.repere) + " · " + echap(p.nom_zone) + "</span>" +
        (p.details ? "<span>" + echap(p.details) + "</span>" : "") +
        "<span>" + echap(p.libelle_confiance) + " · " + echap(p.libelle_expiration) + "</span>" +
        "</div>";
      var m = L.marker([lat, lng], {
        icon: iconeCategorie(p.categorie, p.code_icone || "S"),
        title: (p.categorie_libelle || "") + " — " + (p.repere || ""),
      }).bindPopup(popup);
      couche.addLayer(m);
      points.push([lat, lng]);
    });

    carte.addLayer(couche);
    if (points.length === 1) {
      carte.setView(points[0], 14);
    } else if (points.length > 1) {
      carte.fitBounds(L.latLngBounds(points), { padding: [36, 36], maxZoom: 14 });
    }
  }

  /* 2. Formulaire (/terrain/signaler/) */
  var form = document.getElementById("k24-tr-form");
  if (!form) return;

  var selCat = document.getElementById("id_categorie");
  var selSous = document.getElementById("id_sous_etat");
  var selZone = document.getElementById("id_zone");
  var inputLat = document.getElementById("id_latitude");
  var inputLng = document.getElementById("id_longitude");
  var infoCoord = document.getElementById("k24-tr-coord-info");
  var btnGps = document.getElementById("k24-tr-gps");
  var miniCarteEl = document.getElementById("k24-tr-carte-choix");

  var sousEtats = lireJson("k24-tr-sous-etats");
  var zonesCoords = lireJson("k24-tr-zones-coords") || {};
  var cfgForm = lireJson("k24-tr-config") || {
    tuiles: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    attribution: "© OpenStreetMap",
    centre: { lat: 9.537, lng: -13.678 },
  };

  function majSousEtats() {
    if (!selCat || !selSous || !sousEtats) return;
    var items = sousEtats[selCat.value] || [];
    var actuel = selSous.value;
    selSous.innerHTML = "";
    items.forEach(function (pair) {
      var opt = document.createElement("option");
      opt.value = pair[0];
      opt.textContent = pair[1];
      if (pair[0] === actuel) opt.selected = true;
      selSous.appendChild(opt);
    });
  }

  if (selCat && selSous) {
    majSousEtats();
    selCat.addEventListener("change", majSousEtats);
  }

  var miniCarte = null;
  var repere = null;

  function poserCoords(lat, lng, texte) {
    var la = arrondir3(lat);
    var lo = arrondir3(lng);
    if (inputLat) inputLat.value = la;
    if (inputLng) inputLng.value = lo;
    if (infoCoord) infoCoord.textContent = (texte ? texte + " " : "") + "Zone enregistrée : " + la + ", " + lo + " (arrondi ~110 m).";
    if (!miniCarte) return;
    if (repere) {
      repere.setLatLng([Number(la), Number(lo)]);
    } else {
      repere = L.marker([Number(la), Number(lo)], { draggable: true }).addTo(miniCarte);
      repere.on("dragend", function () {
        var pos = repere.getLatLng();
        poserCoords(pos.lat, pos.lng, "Repère déplacé.");
      });
    }
  }

  if (miniCarteEl && window.L) {
    var initZone = selZone && zonesCoords[selZone.value];
    var lat0 = (inputLat && inputLat.value) ? Number(inputLat.value) : (initZone ? initZone.lat : cfgForm.centre.lat);
    var lng0 = (inputLng && inputLng.value) ? Number(inputLng.value) : (initZone ? initZone.lng : cfgForm.centre.lng);

    miniCarte = L.map("k24-tr-carte-choix", { scrollWheelZoom: false, maxZoom: 17 })
      .setView([lat0, lng0], 13);
    L.tileLayer(cfgForm.tuiles, {
      attribution: cfgForm.attribution,
      maxZoom: 17,
      referrerPolicy: "strict-origin-when-cross-origin",
    }).addTo(miniCarte);

    if (inputLat && inputLat.value && inputLng && inputLng.value) {
      poserCoords(lat0, lng0, "Position sélectionnée.");
    }

    miniCarte.on("click", function (e) {
      poserCoords(e.latlng.lat, e.latlng.lng, "Position placée sur la carte.");
    });

    if (selZone) {
      selZone.addEventListener("change", function () {
        var z = zonesCoords[selZone.value];
        if (!z) return;
        miniCarte.setView([z.lat, z.lng], 13);
        if (inputLat) inputLat.value = "";
        if (inputLng) inputLng.value = "";
        if (repere) { miniCarte.removeLayer(repere); repere = null; }
        if (infoCoord) infoCoord.textContent = "Zone centrée sur " + z.libelle + ". Clique sur la carte si tu veux préciser (arrondi ~110 m).";
      });
    }
  }

  if (btnGps && navigator.geolocation) {
    btnGps.hidden = false;
    btnGps.addEventListener("click", function () {
      if (infoCoord) infoCoord.textContent = "Recherche de ta position…";
      navigator.geolocation.getCurrentPosition(
        function (pos) {
          var lat = pos.coords.latitude;
          var lng = pos.coords.longitude;
          if (miniCarte) miniCarte.setView([lat, lng], 14);
          poserCoords(lat, lng, "Position du téléphone récupérée.");
        },
        function () {
          if (infoCoord) infoCoord.textContent = "Position indisponible. Choisis ta commune ou clique sur la carte.";
        },
        { enableHighAccuracy: false, timeout: 12000, maximumAge: 60000 }
      );
    });
  }
})();
