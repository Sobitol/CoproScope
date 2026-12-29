(function (w, d) {
  "use strict";
  function lireConfig() {
    var noeud = d.getElementById("cs-recherche-config");
    if (!noeud) { return null; }
    try { return JSON.parse(noeud.textContent); } catch (erreur) { return null; }
  }
  var config = lireConfig();
  function pret() { return !!(config && config.endpoint && w.fetch); }

  function poster(corps) {
    return w.fetch(config.endpoint, {
      method: "POST", credentials: "same-origin", cache: "no-store", referrerPolicy: "no-referrer",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(corps)
    }).then(function (reponse) {
      return reponse.json().then(function (donnees) { return { ok: reponse.ok, donnees: donnees, statut: reponse.status }; },
        function () { return { ok: false, donnees: null, statut: reponse.status }; });
    }, function () { return { ok: false, donnees: null, statut: 0 }; });
  }

  function adresse(lien) {
    if (typeof lien !== "string" || lien.charAt(0) !== "/" || lien.charAt(1) === "/") { return ""; }
    var jeton = config && config.jeton ? config.jeton : "";
    if (!jeton || /(^|[?&])token=/.test(lien)) { return lien; }
    return lien + (/\?/.test(lien) ? "&" : "?") + jeton;
  }
  function ouvrir(lien) {
    var url = adresse(lien);
    if (!url) { return false; }
    if (api.surOuverture) { api.surOuverture(url); } else { w.location.assign(url); }
    return true;
  }

  var api = { pret: pret, poster: poster, adresse: adresse, ouvrir: ouvrir, surOuverture: null };
  w.CSRechercheApi = api;
}(window, document));
