/* Formulaire « Proposer un mot » : blocs répétables et champ pluriel selon la classe grammaticale.
   Sans JavaScript, le formulaire reste utilisable (un bloc de chaque) et le serveur vérifie tout. */
(function () {
  var form = document.querySelector(".tc-proposer");
  if (!form) return;
  function renumeroter() {
    form.querySelectorAll('[data-liste="sens"] [data-numero]').forEach(function (el, i) { el.textContent = i + 1; });
  }
  form.addEventListener("click", function (ev) {
    var b = ev.target.closest("[data-ajouter]");
    if (b) {
      var nom = b.getAttribute("data-ajouter");
      var modele = form.querySelector('template[data-modele="' + nom + '"]');
      var liste = form.querySelector('[data-liste="' + nom + '"]');
      liste.appendChild(modele.content.cloneNode(true));
      var champ = liste.lastElementChild && liste.lastElementChild.querySelector("input, textarea");
      if (champ) champ.focus();
      renumeroter();
      return;
    }
    var r = ev.target.closest("[data-retirer]");
    if (r) {
      var el = r.closest("[data-element]");
      var parent = el.parentNode;
      if (parent.getAttribute("data-liste") === "sens" && parent.children.length === 1) return; // garder un sens
      el.remove();
      renumeroter();
    }
  });
  var pos = form.querySelector("#id_pos");
  function nom() {
    var opt = pos && pos.options[pos.selectedIndex];
    var estNom = opt && opt.text.trim().toLowerCase() === "nom";
    form.querySelectorAll("[data-si-nom]").forEach(function (el) { el.hidden = !estNom; });
    var pl = form.querySelector("#id_plural_form");
    if (pl) pl.required = estNom;
  }
  if (pos) { pos.addEventListener("change", nom); nom(); }
  renumeroter();
})();
