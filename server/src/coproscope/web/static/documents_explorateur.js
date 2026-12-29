(function () {
  "use strict";

  if (!document.getElementById("cs-explorateur") || !window.fetch || !window.DOMParser || !window.URL
      || !window.URLSearchParams || !window.FormData || !window.history.pushState) { return; }

  function zone() { return document.getElementById("cs-explorateur"); }

  function cle(adresse) {
    var u = new URL(adresse, window.location.href);
    return (u.searchParams.get("famille") || "") + "|" + (u.searchParams.get("exercice") || "");
  }

  var affichee = cle(window.location.href);

  function remplacer(texte) {
    var neuve = new DOMParser().parseFromString(texte, "text/html").getElementById("cs-explorateur");
    if (!neuve || !zone()) { throw new Error("zone absente"); }
    zone().replaceWith(document.importNode(neuve, true));
  }

  function lire(reponse) {
    if (!reponse.ok) { throw new Error("statut " + reponse.status); }
    return reponse.text();
  }

  function charger(href, empiler) {
    var adresse = new URL(href, window.location.href);
    adresse.searchParams.set("fragment", "1");
    return fetch(adresse.pathname + adresse.search, { credentials: "same-origin", headers: { "Accept": "text/html" } })
      .then(lire)
      .then(function (texte) {
        remplacer(texte);
        affichee = cle(href);
        if (empiler) {

          var cible = new URL(href, window.location.href);
          var lecteur = new URL(window.location.href).searchParams.get("lecteur");
          if (lecteur) { cible.searchParams.set("lecteur", lecteur); }
          window.history.pushState({ csDocuments: affichee }, "", cible.pathname + cible.search + cible.hash);
        }
        var titre = zone().querySelector(".cs-explorateur-liste-tete h4");
        if (titre) { titre.setAttribute("tabindex", "-1"); titre.focus({ preventScroll: true }); }
      })
      .catch(function () { window.location.assign(href); });
  }

  document.addEventListener("click", function (evenement) {
    var lien = evenement.target.closest && evenement.target.closest("#cs-explorateur a[href]");
    if (!lien || evenement.defaultPrevented || evenement.button !== 0
        || evenement.metaKey || evenement.ctrlKey || evenement.shiftKey || evenement.altKey) { return; }
    var adresse = new URL(lien.href, window.location.href);
    if (adresse.pathname !== "/documents" || adresse.origin !== window.location.origin) { return; }
    evenement.preventDefault();
    charger(lien.getAttribute("href"), true);
  });

  document.addEventListener("click", function (evenement) {
    var ligne = evenement.target.closest && evenement.target.closest("#cs-explorateur tbody tr");
    if (!ligne || evenement.defaultPrevented || evenement.button !== 0 || evenement.target.closest("a, button, form")) {
      return;
    }
    var nom = ligne.querySelector("a.cs-explorateur-titre");
    if (nom) { nom.click(); }
  });

  document.addEventListener("submit", function (evenement) {
    var formulaire = evenement.target.closest && evenement.target.closest("#cs-explorateur form[data-cs-tri]");
    if (!formulaire || evenement.defaultPrevented) { return; }
    evenement.preventDefault();
    var colonne = formulaire.querySelector("input[name=colonne]");
    var corps = new URLSearchParams(new FormData(formulaire));
    var terme = new URL(window.location.href).searchParams.get("q");
    if (terme) { corps.set("q", terme); }
    fetch(formulaire.action, { method: "POST", credentials: "same-origin", body: corps,
                               headers: { "Accept": "text/html" } })
      .then(lire)
      .then(function (texte) {
        remplacer(texte);
        var tete = colonne && zone().querySelector('[data-cs-tri-colonne="' + colonne.value + '"] button');
        if (tete) { tete.focus({ preventScroll: true }); }
      })
      .catch(function () { window.location.reload(); });
  });

  window.addEventListener("popstate", function () {
    if (window.location.pathname === "/documents" && cle(window.location.href) !== affichee) {
      charger(window.location.href, false);
    }
  });
})();
