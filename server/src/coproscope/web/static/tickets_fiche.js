(function () {
  "use strict";
  var onglets = [].slice.call(document.querySelectorAll(".barre-onglets [role=tab]"));
  if (!onglets.length) { return; }
  function choisir(cible, focus) {
    onglets.forEach(function (o) {
      var actif = o === cible;
      o.setAttribute("aria-selected", actif ? "true" : "false");
      o.tabIndex = actif ? 0 : -1;
      var panneau = document.getElementById(o.getAttribute("aria-controls"));
      if (panneau) { panneau.hidden = !actif; }
    });
    var url = new URL(window.location.href);
    url.searchParams.set("onglet", cible.getAttribute("data-onglet"));
    window.history.replaceState(null, "", url.toString());
    if (focus) { cible.focus(); }
  }
  onglets.forEach(function (o, i) {
    o.addEventListener("click", function () { choisir(o, false); });
    o.addEventListener("keydown", function (e) {
      var pas = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      if (pas) { e.preventDefault(); choisir(onglets[(i + pas + onglets.length) % onglets.length], true); }
    });
  });
  var ouvert = onglets.filter(function (o) { return o.getAttribute("aria-selected") === "true"; })[0] || onglets[0];
  choisir(ouvert, false);
})();
