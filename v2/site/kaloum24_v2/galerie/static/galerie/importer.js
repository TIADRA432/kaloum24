/* Admin : import de photos par la rédaction, une requête par photo (délai de 25 s de Render). */
(function () {
  "use strict";
  var form = document.getElementById("import-form");
  if (!form || !window.K24Envoi) return;
  var liste = document.getElementById("resultats");
  var avancement = document.getElementById("avancement");
  var bouton = document.getElementById("envoyer");

  function ligne(texte, url) {
    var li = document.createElement("li");
    li.textContent = texte + " ";
    if (url) { var a = document.createElement("a"); a.href = url; a.textContent = "compléter"; li.appendChild(a); }
    liste.appendChild(li);
    return li;
  }

  function lireManifeste(fichier) {
    if (!fichier) return Promise.resolve({});
    return fichier.text().then(function (t) {
      var index = {};
      (JSON.parse(t).photos || []).forEach(function (p) { if (p.fichier) index[p.fichier] = p; });
      return index;
    }).catch(function () { ligne("✘ manifeste.json illisible : ignoré."); return {}; });
  }

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var tous = Array.prototype.slice.call(form.elements.photo.files);
    var manifeste = tous.filter(function (f) { return /\.json$/i.test(f.name); })[0];
    var photos = tous.filter(function (f) { return !/\.json$/i.test(f.name); })
      .sort(function (a, b) { return a.name < b.name ? -1 : 1; });
    if (!photos.length) return;
    bouton.disabled = true;
    var ok = 0, ko = 0;

    lireManifeste(manifeste).then(function (index) {
      (function suivant(i) {
        if (i >= photos.length) {
          bouton.disabled = false;
          avancement.textContent = "Terminé : " + ok + " importée(s), " + ko + " refusée(s).";
          return;
        }
        var f = photos[i];
        avancement.textContent = "Photo " + (i + 1) + " / " + photos.length + "…";
        var li = ligne(f.name + " : préparation…");
        var connue = index[f.name];
        var metaPromesse = connue
          ? Promise.resolve({ latitude: connue.latitude, longitude: connue.longitude, precision_m: connue.precision_m,
                              prise_le: connue.prise_le, source_position: connue.latitude != null ? "exif" : "" })
          : K24Envoi.lireMeta(f).then(function (m) { if (m.latitude !== undefined) m.source_position = "exif"; return m; });
        metaPromesse.then(function (meta) {
          K24Envoi.remplir(form, meta);
          return K24Envoi.reduire(f);
        }).then(function (fichier) {
          var donnees = new FormData(form);
          donnees.delete("photo");
          donnees.set("photo", fichier, fichier.name || f.name);
          li.textContent = f.name + " : envoi…";
          return K24Envoi.envoyer(window.location.href, donnees, function (p) {
            li.textContent = f.name + " : envoi " + Math.round(p * 100) + " %";
          });
        }).then(function (rep) {
          li.textContent = (rep.ok ? "✔ " : "✘ ") + rep.message + " ";
          if (rep.ok && rep.url) {
            var a = document.createElement("a"); a.href = rep.url; a.target = "_blank"; a.textContent = "compléter"; li.appendChild(a);
            ok++;
          } else { ko++; }
          suivant(i + 1);
        });
      })(0);
    });
  });
})();
