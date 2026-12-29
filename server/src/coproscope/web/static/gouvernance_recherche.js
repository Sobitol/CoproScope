(function (w, d) {
  "use strict";
  var montees = {};
  function monter(fenetre) {
    if (montees[fenetre.id] || !w.CSNoteListe) { return; }
    var champ = fenetre.querySelector("[data-gp-champ]"), racine = fenetre.querySelector("[data-gp-liste]"), doc = fenetre.querySelector("[data-gp-doc]");
    var formulaire = fenetre.querySelector("form"), vue = champ.getAttribute("data-recherche-vue"), liste;
    function choisir(ligne) {
      if (!ligne || !ligne.res) { return; }
      doc.value = liste.cleDe(ligne.res);
      liste.fermer();
      if (formulaire.requestSubmit) { formulaire.requestSubmit(); } else { formulaire.submit(); }
    }
    liste = w.CSNoteListe.creer(racine, { choisir: choisir, change: function () { champ.setAttribute("aria-expanded", racine.hidden ? "false" : "true"); } });
    champ.addEventListener("input", function () { if (racine.hidden) { liste.ouvrir(vue, "", champ.value, {}); } else { liste.taper(champ.value); } });
    champ.addEventListener("keydown", function (e) {
      if (racine.hidden) { return; }
      if (e.key === "ArrowDown") { e.preventDefault(); liste.bouger(1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); liste.bouger(-1); }
      else if (e.key === "Enter") { e.preventDefault(); choisir(liste.courante()); }
    });
    fenetre.addEventListener("close", function () { doc.value = ""; champ.value = ""; liste.fermer(); });
    montees[fenetre.id] = true;
  }

  d.addEventListener("click", function (e) {
    var ouvre = e.target.closest("[data-gp-ouvre]");
    var fenetre = ouvre && d.getElementById(ouvre.getAttribute("data-gp-ouvre"));
    if (!fenetre || !fenetre.hasAttribute("data-gp-retour") || !fenetre.classList.contains("gp-recherche")) { return; }
    monter(fenetre);
    w.setTimeout(function () { var champ = fenetre.querySelector("[data-gp-champ]"); if (champ && fenetre.open) { champ.focus(); } }, 0);
  });
})(window, document);
