/* Préparation d'une photo dans le navigateur, avant l'envoi (contribution publique et import de la rédaction).
   1. lire la position GPS et la date dans le fichier ORIGINAL (exifr) — la compression les efface ;
   2. réduire la photo à 2048 px en JPEG (Compressor.js) : ~300 à 600 Ko au lieu de 3 à 8 Mo ;
   3. envoyer avec une barre de progression (XMLHttpRequest).
   Si une étape échoue (HEIC que Chrome ne sait pas décoder…), on envoie l'original : le serveur décide. */
window.K24Envoi = (function () {
  "use strict";

  var COTE = 2048;

  function isoExif(brut, decalage) {
    var m = /^(\d{4}):(\d{2}):(\d{2}) (\d{2}):(\d{2}):(\d{2})/.exec(brut || "");
    if (!m) return "";
    var iso = m[1] + "-" + m[2] + "-" + m[3] + "T" + m[4] + ":" + m[5] + ":" + m[6];
    return /^[+-]\d{2}:\d{2}$/.test(decalage || "") ? iso + decalage : iso;
  }

  function lireMeta(fichier) {
    if (!window.exifr) return Promise.resolve({});
    var meta = {};
    return window.exifr.gps(fichier).then(function (g) {
      if (g && isFinite(g.latitude) && isFinite(g.longitude) && !(g.latitude === 0 && g.longitude === 0)) {
        meta.latitude = g.latitude; meta.longitude = g.longitude;
      }
    }).catch(function () {}).then(function () {
      // (l'option « pick » plante dans le build lite : on nomme les champs par bloc)
      return window.exifr.parse(fichier, { exif: ["DateTimeOriginal", "OffsetTimeOriginal"], gps: ["GPSHPositioningError"], reviveValues: false });
    }).then(function (t) {
      if (t) {
        meta.prise_le = isoExif(t.DateTimeOriginal, t.OffsetTimeOriginal);
        if (meta.latitude !== undefined && isFinite(t.GPSHPositioningError)) meta.precision_m = Number(t.GPSHPositioningError);
      }
      return meta;
    }).catch(function () { return meta; });
  }

  function reduire(fichier) {
    return new Promise(function (resolve) {
      var dejaLeger = fichier.size < 1500000 && /^image\/(jpeg|webp)$/.test(fichier.type);
      if (!window.Compressor || dejaLeger) return resolve(fichier);
      new window.Compressor(fichier, {
        maxWidth: COTE, maxHeight: COTE, quality: 0.82, mimeType: "image/jpeg", convertSize: Infinity,
        retainExif: false, checkOrientation: true,
        success: function (blob) {
          if (blob.size >= fichier.size) return resolve(fichier);
          var nom = (fichier.name || "photo").replace(/\.[^.]+$/, "") + ".jpg";
          try { resolve(new File([blob], nom, { type: "image/jpeg" })); } catch (e) { blob.name = nom; resolve(blob); }
        },
        error: function () { resolve(fichier); },
      });
    });
  }

  function envoyer(url, donnees, surProgression) {
    return new Promise(function (resolve) {
      var x = new XMLHttpRequest();
      x.open("POST", url);
      x.setRequestHeader("X-Requested-With", "XMLHttpRequest");
      x.timeout = 180000;
      if (x.upload && surProgression) {
        x.upload.onprogress = function (e) { if (e.lengthComputable) surProgression(e.loaded / e.total); };
      }
      x.onload = function () {
        var j;
        try { j = JSON.parse(x.responseText); } catch (e) { j = { ok: false, message: "Réponse inattendue du serveur (code " + x.status + ")." }; }
        resolve(j);
      };
      x.onerror = function () { resolve({ ok: false, message: "Échec réseau : vérifiez la connexion et réessayez." }); };
      x.ontimeout = function () { resolve({ ok: false, message: "Envoi trop long : réessayez avec une meilleure connexion." }); };
      x.send(donnees);
    });
  }

  function remplir(form, meta) {
    ["latitude", "longitude", "precision_m", "prise_le", "source_position"].forEach(function (n) {
      var champ = form.elements[n];
      if (champ) champ.value = meta[n] === undefined || meta[n] === null ? "" : meta[n];
    });
  }

  return { lireMeta: lireMeta, reduire: reduire, envoyer: envoyer, remplir: remplir };
})();
