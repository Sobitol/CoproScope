(function () {
  "use strict";
  var CLE = "coproscope.menu.replie";
  var coque = document.querySelector(".cs-app-shell");
  var bouton = document.querySelector(".cs-volet-bascule");
  if (!coque || !bouton) {
    return;
  }

  function lire() {
    try { return window.localStorage.getItem(CLE) === "1"; } catch (erreur) { return false; }
  }

  function ecrire(replie) {
    try { window.localStorage.setItem(CLE, replie ? "1" : "0"); } catch (erreur) {   }
  }

  function appliquer(replie) {
    coque.classList.toggle("cs-menu-replie", replie);
    bouton.setAttribute("aria-expanded", replie ? "false" : "true");
    var libelle = replie ? "Deplier le menu" : "Replier le menu";
    bouton.setAttribute("aria-label", libelle);
    bouton.setAttribute("title", libelle);
  }

  appliquer(lire());
  bouton.addEventListener("click", function () {
    var replie = !coque.classList.contains("cs-menu-replie");
    appliquer(replie);
    ecrire(replie);
  });
}());
