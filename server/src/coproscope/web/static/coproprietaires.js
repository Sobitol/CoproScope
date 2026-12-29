(function (racine) {
  "use strict";

  function plier(texte) {
    return String(texte === null || texte === undefined ? "" : texte)
      .normalize("NFD").replace(/[̀-ͯ]/g, "")
      .toLowerCase().replace(/\s+/g, " ").trim();
  }

  function garder(texteLigne, requete) {
    var texte = plier(texteLigne);
    return plier(requete).split(" ").filter(Boolean).every(function (mot) {
      return texte.indexOf(mot) !== -1;
    });
  }

  function resultat(gardees, total, requete) {
    if (!plier(requete)) { return ""; }
    if (gardees === 0) { return "Aucune ligne de la liste affichée ne contient ce texte."; }
    return gardees + (gardees > 1 ? " lignes" : " ligne") + " sur " + total + (gardees > 1 ? " contiennent" : " contient")
      + " ce texte.";
  }

  function brancher(doc) {
    var champ = doc.getElementById("fcp-recherche");
    var table = doc.querySelector("[data-fcp-liste]");
    var sortie = doc.querySelector("[data-fcp-resultat]");
    if (!champ || !table || !sortie || !table.tBodies.length) { return; }

    var lignes = Array.prototype.filter.call(table.tBodies[0].rows, function (ligne) {
      return ligne.cells.length > 1;
    });
    champ.addEventListener("input", function () {
      var gardees = 0;
      lignes.forEach(function (ligne) {
        var garde = garder(ligne.textContent, champ.value);
        ligne.hidden = !garde;
        if (garde) { gardees += 1; }
      });
      sortie.textContent = resultat(gardees, lignes.length, champ.value);
    });
  }

  function ouvrirFiche(doc, fenetre) {
    var titre = doc.getElementById("fcp-fiche-titre");
    var fiche = doc.querySelector("[data-fcp-fiche]");
    if (!titre || !fiche) { return; }
    var barre = doc.querySelector(".cs-topbar");
    var section = fiche.closest(".fcp");
    var position = fenetre.getComputedStyle(fiche).position;
    var volet = position === "sticky";
    if (position === "fixed") {
      titre.setAttribute("tabindex", "-1");
      titre.focus({ preventScroll: true });
      return;
    }
    var ligne = doc.querySelector(".fcp-table tr.est-choisie");
    var place = null;
    function placer() {
      if (barre && section) { section.style.setProperty("--fcp-sous-la-barre", barre.offsetHeight + "px"); }
      if (volet && ligne) { ligne.scrollIntoView({ block: "center" }); }
      if (!volet) {
        fiche.scrollIntoView({ block: "start" });
        var dessous = barre ? barre.getBoundingClientRect().bottom : 0, haut = fiche.getBoundingClientRect().top;
        if (dessous > haut) { fenetre.scrollBy(0, haut - dessous - 8); }
      }
      place = fenetre.scrollY;
    }
    placer();
    fenetre.addEventListener("load", function () { if (fenetre.scrollY === place) { placer(); } });
    titre.setAttribute("tabindex", "-1");
    titre.focus({ preventScroll: true });
  }

  if (typeof module === "object" && module.exports) {
    module.exports = { plier: plier, garder: garder, resultat: resultat };
  } else if (racine && racine.document) {
    brancher(racine.document);
    ouvrirFiche(racine.document, racine);
  }
})(this);
