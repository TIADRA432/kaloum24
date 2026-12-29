/* Constructeur de blocs structurés pour /edition/ (amélioration progressive, zéro innerHTML). */
(function () {
  "use strict";
  var form = document.getElementById("k24-ed-form");
  var conteneur = document.getElementById("k24-ed-blocs");
  var champJson = document.getElementById("id_blocs_json");
  var blocSimple = document.getElementById("k24-ed-simple-wrap");
  var initEl = document.getElementById("k24-ed-blocs-init");
  var mediasEl = document.getElementById("k24-ed-medias-json");
  var produitsEl = document.getElementById("k24-ed-produits-json");
  if (!form || !conteneur || !champJson || !initEl) return;

  var blocs = [];
  var medias = [];
  var produits = [];
  try { blocs = JSON.parse(initEl.textContent) || []; } catch (_) { blocs = []; }
  try { medias = mediasEl ? JSON.parse(mediasEl.textContent) || [] : []; } catch (_) { medias = []; }
  try { produits = produitsEl ? JSON.parse(produitsEl.textContent) || [] : []; } catch (_) { produits = []; }
  if (!blocs.length) blocs = [{ type: "paragraph", text: "" }];

  if (blocSimple) blocSimple.hidden = true;
  document.getElementById("k24-ed-visuel-wrap").hidden = false;

  var LIBELLES = {
    paragraph: "Paragraphe",
    subheading: "Intertitre",
    quote: "Citation",
    box: "Encadré",
    image: "Image de la médiathèque",
    price_chart: "Graphique de prix",
  };

  function el(tag, attrs, texte) {
    var n = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    }
    if (texte !== undefined) n.textContent = texte;
    return n;
  }

  function champ(labelTxt, inputEl) {
    var wrap = el("div", { class: "k24-cpt-champ" });
    wrap.appendChild(el("label", null, labelTxt));
    wrap.appendChild(inputEl);
    return wrap;
  }

  function synchroniser() {
    champJson.value = JSON.stringify(blocs);
  }

  function dessiner() {
    conteneur.textContent = "";
    blocs.forEach(function (b, idx) {
      var carte = el("div", { class: "k24-ed-bloc-item" });
      var entete = el("div", { class: "k24-ed-bloc-entete" });
      entete.appendChild(el("span", null, (idx + 1) + ". " + (LIBELLES[b.type] || b.type)));

      var outils = el("div", { class: "k24-ed-bloc-outils" });
      if (idx > 0) {
        var bHaut = el("button", { type: "button" }, "Monter");
        bHaut.addEventListener("click", function () {
          var t = blocs[idx - 1]; blocs[idx - 1] = blocs[idx]; blocs[idx] = t; dessiner();
        });
        outils.appendChild(bHaut);
      }
      if (idx < blocs.length - 1) {
        var bBas = el("button", { type: "button" }, "Descendre");
        bBas.addEventListener("click", function () {
          var t = blocs[idx + 1]; blocs[idx + 1] = blocs[idx]; blocs[idx] = t; dessiner();
        });
        outils.appendChild(bBas);
      }
      if (blocs.length > 1) {
        var bSup = el("button", { type: "button" }, "Supprimer");
        bSup.addEventListener("click", function () {
          blocs.splice(idx, 1); dessiner();
        });
        outils.appendChild(bSup);
      }
      entete.appendChild(outils);
      carte.appendChild(entete);

      if (b.type === "paragraph") {
        var ta = el("textarea", { rows: "5", placeholder: "Écris ton paragraphe…" });
        ta.value = b.text || "";
        ta.addEventListener("input", function () { b.text = ta.value; synchroniser(); });
        carte.appendChild(ta);
      } else if (b.type === "subheading") {
        var inp = el("input", { type: "text", maxlength: "200", placeholder: "Titre de section" });
        inp.value = b.text || "";
        inp.addEventListener("input", function () { b.text = inp.value; synchroniser(); });
        carte.appendChild(inp);
      } else if (b.type === "quote") {
        var tq = el("textarea", { rows: "3", placeholder: "Texte de la citation…" });
        tq.value = b.quote || "";
        tq.addEventListener("input", function () { b.quote = tq.value; synchroniser(); });
        var ia = el("input", { type: "text", maxlength: "160", placeholder: "Qui parle ? (nom, fonction)" });
        ia.value = b.attribution || "";
        ia.addEventListener("input", function () { b.attribution = ia.value; synchroniser(); });
        carte.appendChild(champ("Citation", tq));
        carte.appendChild(champ("Attribution (facultatif)", ia));
      } else if (b.type === "box") {
        var it = el("input", { type: "text", maxlength: "160", placeholder: "Titre de l'encadré" });
        it.value = b.title || "";
        it.addEventListener("input", function () { b.title = it.value; synchroniser(); });
        var tx = el("textarea", { rows: "4", placeholder: "Contenu de l'encadré…" });
        tx.value = b.text || "";
        tx.addEventListener("input", function () { b.text = tx.value; synchroniser(); });
        carte.appendChild(champ("Titre", it));
        carte.appendChild(champ("Texte", tx));
      } else if (b.type === "image") {
        var sel = el("select");
        sel.appendChild(el("option", { value: "" }, "— Choisir une image de ta médiathèque —"));
        medias.forEach(function (m) {
          var opt = el("option", { value: String(m.id) }, m.title);
          if (String(b.image_id || "") === String(m.id)) opt.selected = true;
          sel.appendChild(opt);
        });
        sel.addEventListener("change", function () { b.image_id = sel.value ? Number(sel.value) : ""; synchroniser(); });
        var il = el("input", { type: "text", maxlength: "255", placeholder: "Légende" });
        il.value = b.caption || "";
        il.addEventListener("input", function () { b.caption = il.value; synchroniser(); });
        var ic = el("input", { type: "text", maxlength: "160", placeholder: "Crédit photo" });
        ic.value = b.credit || "";
        ic.addEventListener("input", function () { b.credit = ic.value; synchroniser(); });
        carte.appendChild(champ("Image", sel));
        carte.appendChild(champ("Légende", il));
        carte.appendChild(champ("Crédit photo", ic));
      } else if (b.type === "price_chart") {
        var sp = el("select");
        sp.appendChild(el("option", { value: "" }, "— Choisir un produit du baromètre —"));
        produits.forEach(function (p) {
          var opt = el("option", { value: String(p.id) }, p.nom + " (" + p.unite + ")");
          if (String(b.produit_id || "") === String(p.id)) opt.selected = true;
          sp.appendChild(opt);
        });
        sp.addEventListener("change", function () { b.produit_id = sp.value ? Number(sp.value) : ""; synchroniser(); });
        var itp = el("input", { type: "text", maxlength: "160", placeholder: "Titre du graphique (facultatif)" });
        itp.value = b.titre || "";
        itp.addEventListener("input", function () { b.titre = itp.value; synchroniser(); });
        var inm = el("input", { type: "number", min: "3", max: "24" });
        inm.value = String(b.nb_mois || 12);
        inm.addEventListener("input", function () { b.nb_mois = Number(inm.value) || 12; synchroniser(); });
        carte.appendChild(champ("Produit", sp));
        carte.appendChild(champ("Titre personnalisé", itp));
        carte.appendChild(champ("Nombre de mois (3 à 24)", inm));
      }

      conteneur.appendChild(carte);
    });
    synchroniser();
  }

  document.querySelectorAll("[data-ed-ajout]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var type = btn.getAttribute("data-ed-ajout");
      if (type === "quote") blocs.push({ type: "quote", quote: "", attribution: "" });
      else if (type === "box") blocs.push({ type: "box", title: "", text: "" });
      else if (type === "image") blocs.push({ type: "image", image_id: "", alt: "", caption: "", credit: "" });
      else if (type === "price_chart") blocs.push({ type: "price_chart", produit_id: "", titre: "", nb_mois: 12 });
      else blocs.push({ type: type, text: "" });
      dessiner();
    });
  });

  form.addEventListener("submit", synchroniser);
  dessiner();
})();
