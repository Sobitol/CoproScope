(function (w, d) {
  "use strict";
  var PARAMETRES = ["geste_fait", "geste_dossier", "geste_attendue", "geste_doc", "geste_choix", "geste_retrait", "geste_refus"];
  function fenetre(cible) { return cible && d.getElementById(cible); }
  d.addEventListener("click", function (e) {
    var ouvre = e.target.closest("[data-gp-ouvre]");
    if (ouvre) {
      var f = fenetre(ouvre.getAttribute("data-gp-ouvre"));
      if (f && f.showModal && !f.open) { f.showModal(); }
      return;
    }
    if (e.target.closest("[data-gp-ferme]")) {
      var boite = e.target.closest("dialog");
      if (boite) { boite.close(); }
      return;
    }

    if (e.target.tagName === "DIALOG" && e.target.classList.contains("gp-boite")) { e.target.close(); }
  });

  d.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && e.target.matches && e.target.matches("form.gp-g input[name=raison]")) { e.preventDefault(); }
  });
  function boutons(formulaire) { return formulaire.querySelectorAll("button[type=submit]"); }
  d.addEventListener("submit", function (e) {
    var formulaire = e.target;
    if (e.defaultPrevented || !formulaire.classList.contains("gp-g")) { return; }
    if (formulaire.hasAttribute("data-gp-parti")) { e.preventDefault(); return; }
    formulaire.setAttribute("data-gp-parti", "");

    w.setTimeout(function () {
      if (!formulaire.hasAttribute("data-gp-parti")) { return; }
      Array.prototype.forEach.call(boutons(formulaire), function (b) { b.disabled = true; });
    }, 0);
  });

  w.addEventListener("pageshow", function (e) {
    if (!e.persisted) { return; }
    Array.prototype.forEach.call(d.querySelectorAll("form[data-gp-parti]"), function (formulaire) {
      formulaire.removeAttribute("data-gp-parti");
      Array.prototype.forEach.call(boutons(formulaire), function (b) { b.disabled = false; });
    });
  });
  var annonce = d.querySelector("[data-gp-annonce]");
  if (!annonce) { return; }
  try {
    var url = new URL(w.location.href);
    PARAMETRES.forEach(function (nom) { url.searchParams.delete(nom); });
    w.history.replaceState(null, "", url.pathname + url.search + url.hash);
  } catch (erreur) {   }
  w.setTimeout(function () { annonce.hidden = true; }, 8000);
})(window, document);
