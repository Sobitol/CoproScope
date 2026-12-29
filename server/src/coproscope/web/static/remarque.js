(function () {
  "use strict";

  var ECHEC = "La remarque n'a pas pu être gardée sur ce poste. Elle reste dans le champ : réessayez.";
  var VIDE = "Écrivez d'abord votre remarque.";

  function onReady(fn) {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", fn);
    } else {
      fn();
    }
  }

  function adresseDeLaPage() {
    var parametres = new URLSearchParams(window.location.search);
    parametres.delete("token");
    var reste = parametres.toString();
    return window.location.pathname + (reste ? "?" + reste : "");
  }

  function titreDeLaPage() {
    var titre = document.querySelector(".cs-topbar-page");
    return ((titre && titre.textContent) || document.title || "").replace(/\s+/g, " ").trim();
  }

  onReady(function () {
    var racine = document.querySelector("[data-cs-remarque]");
    if (!racine) {
      return;
    }
    var bulle = racine.querySelector("[data-cs-remarque-bulle]");
    var panneau = racine.querySelector("[data-cs-remarque-panneau]");
    var formulaire = panneau && panneau.querySelector("form");
    var annuler = racine.querySelector("[data-cs-remarque-annuler]");
    var etat = racine.querySelector("[data-cs-remarque-etat]");
    if (!bulle || !panneau || !formulaire) {
      return;
    }
    var champ = formulaire.elements.texte;
    var garder = formulaire.querySelector("[type=submit]");
    var minuteur = null;

    function dire(message, echec) {
      etat.textContent = message;
      etat.classList.toggle("cs-remarque-etat--echec", !!echec);
    }

    function ouvrir() {
      panneau.hidden = false;
      bulle.setAttribute("aria-expanded", "true");
      dire("", false);
      champ.focus();
    }

    function fermer(rendreLaMain) {
      window.clearTimeout(minuteur);
      panneau.hidden = true;
      bulle.setAttribute("aria-expanded", "false");
      if (rendreLaMain) {
        bulle.focus();
      }
    }

    bulle.addEventListener("click", function () {
      if (panneau.hidden) {
        ouvrir();
      } else {
        fermer(true);
      }
    });

    annuler.addEventListener("click", function () {
      champ.value = "";
      fermer(true);
    });

    panneau.addEventListener("keydown", function (evenement) {
      if (evenement.key === "Escape") {
        fermer(true);
      }
    });

    formulaire.addEventListener("submit", function (evenement) {
      evenement.preventDefault();
      if (!champ.value.trim()) {
        dire(VIDE, true);
        champ.focus();
        return;
      }
      formulaire.elements.page_adresse.value = adresseDeLaPage();
      formulaire.elements.page_titre.value = titreDeLaPage();
      garder.disabled = true;
      fetch(formulaire.action, {
        method: "POST",
        credentials: "same-origin",
        headers: { Accept: "application/json" },
        body: new URLSearchParams(new FormData(formulaire))
      })
        .then(function (reponse) {
          return reponse.json().then(function (corps) {
            return { ok: reponse.ok && corps.ok, message: corps.message };
          });
        })
        .then(function (resultat) {
          if (resultat.ok) {
            champ.value = "";
            dire(resultat.message, false);
            minuteur = window.setTimeout(function () { fermer(true); }, 1800);
          } else {
            dire(resultat.message || ECHEC, true);
          }
        })
        .catch(function () {
          dire(ECHEC, true);
        })
        .then(function () {
          garder.disabled = false;
        });
    });
  });
})();
