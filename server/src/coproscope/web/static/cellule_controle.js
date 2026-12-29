(function (w, d) {
  "use strict";
  function basculer(bouton, cible) {
    var ouvert = bouton.getAttribute("aria-expanded") !== "true";
    bouton.setAttribute("aria-expanded", String(ouvert));
    cible.hidden = !ouvert;
  }
  d.addEventListener("click", function (e) {
    var cellule = e.target.closest("[data-cellule]");
    if (!cellule) { return; }
    var lire = e.target.closest("[data-cc-lire]"), machine = e.target.closest("[data-cc-machine]");
    var cible = lire ? cellule.querySelector("[data-cc-lignes]") : machine ? cellule.querySelector("[data-cc-derriere]") : null;
    if (cible) { basculer(lire || machine, cible); }
  });

  d.addEventListener("dblclick", function (e) {
    var texte = e.target.closest("[data-cc-texte]");
    var cellule = texte && texte.closest("[data-cellule]");
    var crayon = cellule && cellule.querySelector("[data-cc-modifier]");
    if (crayon) { e.preventDefault(); crayon.click(); }
  });
})(window, document);
