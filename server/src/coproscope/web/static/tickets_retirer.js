(function () {
  "use strict";
  var AUTRE = "autre";

  function ligneDe(bouton) { return bouton.closest("tr.cv-ligne"); }
  function detailDe(tr) { return tr.parentNode.querySelector('tr.cv-detail[data-de="' + tr.dataset.id + '"]'); }

  function motifPret(form) {
    var choisi = form.querySelector("input[name=motif]:checked");
    if (!choisi) { return false; }
    if (choisi.value !== AUTRE) { return true; }
    return form.querySelector("input[name=motif_libre]").value.trim() !== "";
  }

  function mettreAJour(form) {
    var choisi = form.querySelector("input[name=motif]:checked");
    var libre = form.querySelector("[data-retrait-libre]");
    var autre = !!choisi && choisi.value === AUTRE;
    libre.hidden = !autre;
    form.querySelector("[data-retrait-valider]").disabled = !motifPret(form);
    return autre;
  }

  function ouvrir(bouton) {
    var tr = ligneDe(bouton), d = tr && detailDe(tr);
    if (!d) { return; }
    tr.setAttribute("data-ouverte", "1"); d.hidden = false;
    bouton.setAttribute("aria-expanded", "true");
    var form = d.querySelector("form"), premier = form.querySelector("input[type=radio]");
    mettreAJour(form);
    if (premier) { premier.focus(); }
  }

  function fermer(form, rendreLeFocus) {
    var d = form.closest("tr.cv-detail"), tr = d && d.parentNode.querySelector('tr.cv-ligne[data-id="' + d.getAttribute("data-de") + '"]');
    if (!d || !tr) { return; }
    d.hidden = true; tr.setAttribute("data-ouverte", "0");
    var bouton = tr.querySelector("[data-retirer-piece]");
    if (bouton) { bouton.setAttribute("aria-expanded", "false"); if (rendreLeFocus) { bouton.focus(); } }
    form.reset(); mettreAJour(form);
  }

  document.addEventListener("click", function (e) {
    var ouvre = e.target.closest("[data-retirer-piece]");
    if (ouvre) {
      e.preventDefault();
      var tr = ligneDe(ouvre), d = tr && detailDe(tr);
      if (d && !d.hidden) { fermer(d.querySelector("form"), true); } else { ouvrir(ouvre); }
      return;
    }
    var annule = e.target.closest("[data-retrait-annuler]");
    if (annule) { fermer(annule.closest("form"), true); }
  });
  document.addEventListener("change", function (e) {
    var form = e.target.closest && e.target.closest("[data-retrait-piece]");
    if (!form) { return; }
    var autre = mettreAJour(form);
    if (autre && e.target.name === "motif") { form.querySelector("input[name=motif_libre]").focus(); }
  });
  document.addEventListener("input", function (e) {
    var form = e.target.closest && e.target.closest("[data-retrait-piece]");
    if (form) { mettreAJour(form); }
  });
  document.addEventListener("keydown", function (e) {
    var form = e.target.closest && e.target.closest("[data-retrait-piece]");
    if (!form) { return; }
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); fermer(form, true); return; }
    if (e.key === "Enter" && e.target.tagName !== "BUTTON") {
      e.preventDefault();
      if (motifPret(form)) { if (form.requestSubmit) { form.requestSubmit(); } else { form.submit(); } }
    }
  }, true);

  var cible = window.location.hash && document.getElementById(window.location.hash.slice(1));
  if (cible && cible.classList.contains("cv-ajouter")) { cible.focus(); }
})();
