/* Admin vitrine : envoie les photos d'une réalisation une par une, réduites dans le navigateur. */
(function () {
  "use strict";
  var form = document.getElementById("photos-form");
  if (!form || !window.K24Envoi) return;
  var liste = document.getElementById("resultats");
  var avancement = document.getElementById("avancement");
  var bouton = document.getElementById("envoyer");

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var photos = Array.prototype.slice.call(form.elements.photo.files);
    if (!photos.length) return;
    bouton.disabled = true;
    var ok = 0;
    (function suivant(i) {
      if (i >= photos.length) {
        avancement.textContent = ok + " photo(s) ajoutée(s). Rechargement…";
        setTimeout(function () { window.location.reload(); }, ok ? 800 : 0);
        return;
      }
      var f = photos[i];
      var li = document.createElement("li");
      li.textContent = f.name + " : préparation…";
      liste.appendChild(li);
      avancement.textContent = "Photo " + (i + 1) + " / " + photos.length + "…";
      K24Envoi.reduire(f).then(function (fichier) {
        var donnees = new FormData();
        donnees.append("csrfmiddlewaretoken", form.elements.csrfmiddlewaretoken.value);
        donnees.append("photo", fichier, fichier.name || f.name);
        return K24Envoi.envoyer(window.location.href, donnees, function (p) {
          li.textContent = f.name + " : envoi " + Math.round(p * 100) + " %";
        });
      }).then(function (rep) {
        li.textContent = (rep.ok ? "✔ " : "✘ ") + rep.message;
        if (rep.ok) ok++;
        suivant(i + 1);
      });
    })(0);
  });
})();
