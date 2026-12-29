(function () {
  "use strict";
  var grille = document.querySelector(".cs-acc-grille[data-cs-disposition]");
  if (!grille) {
    return;
  }
  var adresse = grille.getAttribute("data-cs-disposition");
  var statut = document.querySelector("[data-cs-acc-statut]");

  function espaces() {
    return Array.prototype.filter.call(grille.children, function (e) { return e.hasAttribute("data-cs-espace"); });
  }

  function dire(texte) {
    if (statut) { statut.textContent = texte; }
  }

  function enregistrer(annonce) {
    var ordre = espaces().map(function (e) { return e.getAttribute("data-cs-espace"); });
    dire(annonce);
    return fetch(adresse, {
      method: "POST",
      credentials: "same-origin",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ordre: ordre})
    }).then(function (reponse) {
      return reponse.json().catch(function () { return {ok: false}; });
    }).then(function (corps) {
      dire(annonce + " " + (corps && corps.message ? corps.message : "La disposition n'a pas pu être enregistrée."));
    }, function () {
      dire(annonce + " La disposition n'a pas pu être enregistrée : CoproScope ne répond pas.");
    });
  }

  function deplacer(espace, cible) {
    if (!cible || cible === espace) { return false; }
    var liste = espaces();
    grille.insertBefore(espace, liste.indexOf(espace) < liste.indexOf(cible) ? cible.nextSibling : cible);
    return true;
  }

  function annonce(espace) {
    var liste = espaces();
    return "Espace « " + espace.getAttribute("data-cs-titre") + " » en position " + (liste.indexOf(espace) + 1) +
      " sur " + liste.length + ".";
  }

  espaces().forEach(function (espace) {
    var poignee = espace.querySelector("[data-cs-poignee]");
    if (!poignee) { return; }

    poignee.addEventListener("keydown", function (evenement) {
      var liste = espaces(), i = liste.indexOf(espace), cible = null;
      if (evenement.key === "ArrowUp" || evenement.key === "ArrowLeft") { cible = liste[i - 1]; }
      else if (evenement.key === "ArrowDown" || evenement.key === "ArrowRight") { cible = liste[i + 1]; }
      else if (evenement.key === "Home") { cible = liste[0]; }
      else if (evenement.key === "End") { cible = liste[liste.length - 1]; }
      else { return; }
      evenement.preventDefault();
      if (deplacer(espace, cible)) {
        poignee.focus();
        enregistrer(annonce(espace));
      }
    });

    var survol = null;
    function nettoyer() {
      espace.classList.remove("cs-acc-tenu");
      if (survol) { survol.classList.remove("cs-acc-cible"); }
      survol = null;
    }
    poignee.addEventListener("pointerdown", function (evenement) {
      if (evenement.button !== 0) { return; }
      evenement.preventDefault();
      poignee.setPointerCapture(evenement.pointerId);
      espace.classList.add("cs-acc-tenu");
    });
    poignee.addEventListener("pointermove", function (evenement) {
      if (!espace.classList.contains("cs-acc-tenu")) { return; }
      var dessous = document.elementFromPoint(evenement.clientX, evenement.clientY);
      var cible = dessous && dessous.closest("[data-cs-espace]");
      cible = cible && cible.parentNode === grille && cible !== espace ? cible : null;
      if (cible !== survol) {
        if (survol) { survol.classList.remove("cs-acc-cible"); }
        survol = cible;
        if (survol) { survol.classList.add("cs-acc-cible"); }
      }
    });
    poignee.addEventListener("pointerup", function () {
      var cible = survol;
      nettoyer();
      if (deplacer(espace, cible)) {
        poignee.focus();
        enregistrer(annonce(espace));
      }
    });
    poignee.addEventListener("pointercancel", nettoyer);
  });
}());
