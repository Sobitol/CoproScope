(function (w, d) {
  "use strict";
  var monte = false;
  function monter(fen) {
    if (monte || !w.CSNoteListe) { return; }
    var champ = fen.querySelector("[data-rattacher-champ]"), racine = fen.querySelector("[data-rattacher-liste]");
    var vers = fen.querySelector("[data-rattacher-vers]"), dite = fen.querySelector("[data-rattacher-choisie]"), pastille = fen.querySelector("[data-rattacher-pastille]");
    var retirer = fen.querySelector("[data-rattacher-retirer]"), vue = champ.getAttribute("data-recherche-vue"), liste;
    function choisir(l) {
      if (!l || !l.res) { return; }
      vers.value = liste.cleDe(l.res);
      dite.textContent = l.res.libelle || l.res.titre || vers.value; pastille.hidden = false; retirer.hidden = false;
      champ.value = ""; liste.fermer(); champ.setAttribute("aria-expanded", "false");
    }
    function effacer() { vers.value = ""; dite.textContent = ""; pastille.hidden = true; retirer.hidden = true; }
    retirer.addEventListener("click", function () { effacer(); champ.focus(); });
    liste = w.CSNoteListe.creer(racine, { choisir: choisir, change: function () { champ.setAttribute("aria-expanded", racine.hidden ? "false" : "true"); } });
    champ.addEventListener("focus", function () { liste.ouvrir(vue, "", champ.value, {}); });
    champ.addEventListener("input", function () { if (racine.hidden) { liste.ouvrir(vue, "", champ.value, {}); } else { liste.taper(champ.value); } });
    champ.addEventListener("keydown", function (e) {
      if (racine.hidden) { return; }
      if (e.key === "ArrowDown") { e.preventDefault(); liste.bouger(1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); liste.bouger(-1); }
      else if (e.key === "Enter") { e.preventDefault(); choisir(liste.courante()); }
      else if (e.key === "Escape") { e.stopPropagation(); liste.fermer(); }
    });
    fen.addEventListener("close", effacer);
    monte = true;
  }

  d.addEventListener("click", function (e) {
    var bouton = e.target.closest("[data-ouvrir-fenetre='rattacher']");
    if (!bouton) { return; }
    var fen = d.getElementById("fenetre-rattacher");
    if (!fen) { return; }
    var op = bouton.getAttribute("data-operation_id");
    Array.prototype.forEach.call(fen.querySelectorAll("[data-pour]"), function (f) {
      var pour = f.getAttribute("data-pour") === op;
      f.hidden = !pour; f.disabled = !pour;
    });
    monter(fen);
  });
})(window, document);
