(function () {
  "use strict";
  var ouverte = null, retour = null;
  function fermer() {
    if (!ouverte) { return; }
    ouverte.hidden = true; ouverte = null;
    if (retour) { retour.focus(); }
  }
  function ouvrir(fen, depuis) {
    fermer(); ouverte = fen; retour = depuis || null; fen.hidden = false;
    var premier = fen.querySelector("input:not([type=hidden]):not([type=radio]), textarea, select, button.principal");
    if (premier) { premier.focus(); }
  }
  document.addEventListener("click", function (e) {
    var o = e.target.closest("[data-ouvrir-fenetre]");
    if (o) {
      var fen = document.getElementById("fenetre-" + o.getAttribute("data-ouvrir-fenetre"));
      if (fen) {
        e.preventDefault();
        [].forEach.call(fen.querySelectorAll("[data-recoit]"), function (c) { c.value = o.getAttribute("data-" + c.getAttribute("data-recoit")) || ""; });
        ouvrir(fen, o);
      }
      return;
    }
    if (e.target.closest("[data-fermer]") || (ouverte && e.target === ouverte)) { fermer(); }
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") { fermer(); } });
  var deja = document.querySelector(".fenetre:not([hidden])");
  if (deja) { ouverte = deja; var champ = deja.querySelector(".f-refus") ? null : deja.querySelector("input[type=text]"); if (champ) { champ.focus(); } }
})();
