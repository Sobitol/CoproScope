(function () {
  "use strict";

  var CLE_MODE = "coproscope.lecteur.mode";
  var CLE_LARGEUR = "coproscope.lecteur.largeur.";
  var LARGEUR_PAR_DEFAUT = { tiroir: 56, volet: 50 };
  var ZOOMS = [0.5, 0.67, 0.8, 1, 1.25, 1.5, 2];
  var LIGNE = 0.3;

  function lire(cle, defaut) {
    try { var valeur = window.localStorage.getItem(cle); return valeur === null ? defaut : valeur; } catch (erreur) { return defaut; }
  }
  function ecrire(cle, valeur) {
    try { window.localStorage.setItem(cle, valeur); } catch (erreur) {   }
  }

  function initialiser(racine, surPage) {
    var doc = racine.querySelector("[data-cs-lecteur-doc]");
    if (!doc) { return null; }
    var pages = racine.querySelector("[data-cs-lecteur-pages]");
    var feuilles = Array.prototype.slice.call(pages.querySelectorAll("[data-page]"));
    var outils = racine.querySelector("[data-cs-lecteur-outils]");
    var saisie = racine.querySelector("[data-cs-lecteur-saisie]");
    var marques = racine.querySelector("[data-cs-lecteur-marques]");
    var revenir = racine.querySelector("[data-cs-lecteur-revenir]");
    var libelleZoom = racine.querySelector("[data-cs-lecteur-zoom-libelle]");
    var arrivee = parseInt(pages.getAttribute("data-arrivee"), 10) || 1;
    var zoom = 1;
    var attente = false;

    function feuille(n) { return feuilles[Math.max(1, Math.min(feuilles.length, n)) - 1]; }

    function haut(element) { return element.getBoundingClientRect().top - doc.getBoundingClientRect().top + doc.scrollTop; }

    function allerPage(n, doux) {
      var cible = feuille(n);
      if (!cible) { return; }
      doc.scrollTo({ top: Math.max(0, haut(cible) - 8), behavior: doux ? "smooth" : "auto" });
      suivre();
    }

    function courante() {
      var ligne = doc.getBoundingClientRect().top + doc.clientHeight * LIGNE;
      for (var i = 0; i < feuilles.length; i += 1) {
        if (feuilles[i].getBoundingClientRect().bottom >= ligne) { return i + 1; }
      }
      return feuilles.length;
    }

    function suivre() {
      var n = courante();
      if (saisie && document.activeElement !== saisie) { saisie.value = String(n); }
      if (surPage) { surPage(n); }
      if (revenir) {
        var cible = feuille(arrivee).getBoundingClientRect();
        var cadre = doc.getBoundingClientRect();
        var visible = cible.bottom > cadre.top + 10 && cible.top < cadre.bottom - 10;
        revenir.hidden = visible || feuilles.length < 2;
        revenir.textContent = "Revenir à la page " + arrivee;
      }
      vue();
    }

    function marquer() {
      if (!marques) { return; }
      var citees = feuilles.filter(function (f) { return f.classList.contains("est-citee"); });
      marques.hidden = citees.length === 0 || doc.scrollHeight <= doc.clientHeight;
      if (marques.hidden) { return; }
      var total = doc.scrollHeight;
      marques.textContent = "";
      var cadre = document.createElement("span");
      cadre.className = "cs-lecteur-vue";
      marques.appendChild(cadre);
      citees.forEach(function (f) {
        var marque = document.createElement("button");
        marque.type = "button";
        marque.className = "cs-lecteur-marque";
        marque.tabIndex = -1;
        marque.style.top = (haut(f) / total * 100).toFixed(2) + "%";
        marque.title = "La décision s'appuie sur la page " + f.getAttribute("data-page");
        marque.addEventListener("click", function () { allerPage(parseInt(f.getAttribute("data-page"), 10), true); });
        marques.appendChild(marque);
      });
      vue();
    }

    function vue() {
      var cadre = marques && marques.querySelector(".cs-lecteur-vue");
      if (!cadre) { return; }
      cadre.style.top = (doc.scrollTop / doc.scrollHeight * 100).toFixed(2) + "%";
      cadre.style.height = Math.max(2, doc.clientHeight / doc.scrollHeight * 100).toFixed(2) + "%";
    }

    function tailles() {
      var largeur = Math.max(1, Math.round(pages.getBoundingClientRect().width));
      feuilles.forEach(function (f) { var image = f.querySelector("img"); if (image) { image.sizes = largeur + "px"; } });
    }

    function zoomer(sens) {
      var n = courante();
      var i = ZOOMS.indexOf(zoom);
      zoom = sens === "largeur" ? 1 : ZOOMS[Math.max(0, Math.min(ZOOMS.length - 1, i + (sens === "plus" ? 1 : -1)))];
      pages.style.setProperty("--cs-lecteur-zoom", String(zoom));
      if (libelleZoom) { libelleZoom.textContent = zoom === 1 ? "Largeur" : Math.round(zoom * 100) + " %"; }
      tailles();
      allerPage(n, false);
      marquer();
    }

    doc.addEventListener("scroll", function () {
      if (attente) { return; }
      attente = true;
      window.requestAnimationFrame(function () { attente = false; suivre(); });
    });
    if (saisie) {
      saisie.addEventListener("change", function () { allerPage(parseInt(saisie.value, 10) || 1, false); });
    }
    if (revenir) { revenir.addEventListener("click", function () { allerPage(arrivee, true); }); }
    racine.querySelectorAll("[data-cs-lecteur-zoom]").forEach(function (bouton) {
      bouton.addEventListener("click", function () { zoomer(bouton.getAttribute("data-cs-lecteur-zoom")); });
    });
    if (outils) { outils.hidden = false; }

    tailles();
    allerPage(arrivee, false);
    marquer();
    return { allerPage: allerPage, courante: courante, marquer: marquer, tailles: tailles };
  }

  var hote = document.getElementById("cs-lecteur-hote");
  var contenu = hote && hote.querySelector("[data-cs-lecteur-contenu]");
  var poignee = hote && hote.querySelector("[data-cs-lecteur-poignee]");
  var pleinePage = document.querySelector('[data-cs-lecteur-hote="page"]');

  var etat = { mode: "tiroir", actuel: null, lecteur: null, rang: 0, precedent: "", base: false, origine: null };

  function largeurDe(mode) {
    var valeur = parseFloat(lire(CLE_LARGEUR + mode, String(LARGEUR_PAR_DEFAUT[mode])));
    return isFinite(valeur) ? valeur : LARGEUR_PAR_DEFAUT[mode];
  }

  function borner(pourcent) {
    var total = window.innerWidth || 1;
    var menu = document.querySelector(".cs-sidebar");
    var reserve = etat.mode === "volet" ? (menu ? menu.getBoundingClientRect().width : 0) + 300 : 60;
    var pixels = Math.max(360, Math.min(total - reserve, pourcent / 100 * total));
    return Math.max(20, Math.min(96, pixels / total * 100));
  }

  var ECART = 16;
  var LARGEUR_MINIMALE = 180;

  function rangerLesZones() {
    var bord = !hote || hote.hidden ? Infinity : hote.getBoundingClientRect().left;
    document.querySelectorAll("[data-cs-a-cote-du-lecteur]").forEach(function (zone) {
      var parent = zone.parentElement;
      if (!parent) { return; }
      var cadre = parent.getBoundingClientRect();
      var style = window.getComputedStyle(parent);
      var gauche = cadre.left + (parseFloat(style.paddingLeft) || 0);
      var droite = cadre.right - (parseFloat(style.paddingRight) || 0);
      var couvert = Math.max(0, Math.ceil(droite - bord + ECART));
      couvert = Math.min(couvert, Math.max(0, Math.floor(droite - gauche - LARGEUR_MINIMALE)));
      zone.style.marginRight = couvert ? couvert + "px" : "";
    });
  }

  function pieceDe(href) {
    try { return new URL(href || "", window.location.href).searchParams.get("piece") || ""; } catch (erreur) { return ""; }
  }

  var pieceMarquee = "";

  function marquerLesDocuments() {
    var actif = hote.hidden ? null : contenu.querySelector(".cs-lecteur-onglets a[aria-current='page']");
    var piece = actif ? pieceDe(actif.getAttribute("href")) : "";
    var ouverts = [];
    document.querySelectorAll("a[data-cs-document-lien]").forEach(function (lien) {
      var ouvert = piece !== "" && pieceDe(lien.getAttribute("href")) === piece;
      if (ouvert) { lien.setAttribute("aria-current", "true"); ouverts.push(lien); } else { lien.removeAttribute("aria-current"); }
      var mot = lien.parentElement && lien.parentElement.querySelector("[data-cs-document-ouvert]");
      if (mot) { mot.hidden = !ouvert; }
    });

    if (piece !== pieceMarquee) {
      pieceMarquee = piece;
      var visible = ouverts.filter(function (lien) { return lien.checkVisibility ? lien.checkVisibility() : lien.offsetParent !== null; })[0];
      if (visible) { visible.scrollIntoView({ block: "nearest", inline: "nearest" }); }
    }
  }

  function appliquer(mode, pourcent) {
    etat.mode = mode === "volet" ? "volet" : "tiroir";
    var largeur = borner(typeof pourcent === "number" ? pourcent : largeurDe(etat.mode));
    document.documentElement.style.setProperty("--cs-lecteur-largeur", largeur.toFixed(1) + "%");
    document.body.setAttribute("data-cs-lecteur-mode", etat.mode);
    hote.querySelectorAll("[data-cs-lecteur-mode]").forEach(function (bouton) {
      bouton.setAttribute("aria-pressed", bouton.getAttribute("data-cs-lecteur-mode") === etat.mode ? "true" : "false");
    });
    if (etat.lecteur) { etat.lecteur.tailles(); etat.lecteur.marquer(); }
    rangerLesZones();
    return largeur;
  }

  function marquerLaLigne() {
    var racine = contenu.querySelector("[data-cs-lecteur-racine]");
    var sujet = (!hote.hidden && racine && racine.getAttribute("data-cs-lecteur-sujet")) || "";
    document.querySelectorAll("[data-cs-ligne]").forEach(function (ligne) {
      var ouverte = sujet !== "" && ligne.getAttribute("data-cs-ligne") === sujet;
      if (ouverte) { ligne.setAttribute("data-cs-lecteur-ouverte", ""); } else { ligne.removeAttribute("data-cs-lecteur-ouverte"); }
      var mot = ligne.querySelector("[data-cs-lecteur-mot]");
      if (mot) { mot.hidden = !ouverte; }
    });
    marquerLesDocuments();
    rangerLesZones();
  }

  function brancher(titre) {
    var racine = contenu.querySelector("[data-cs-lecteur-racine]");
    if (!racine) { return; }
    etat.actuel = { href: etat.actuel.href, titre: titre || (racine.querySelector("[data-cs-lecteur-titre]") || {}).textContent || "" };
    etat.lecteur = initialiser(racine, noterLaPage);

    var ouverte = racine.querySelector(".cs-lecteur-onglets a[aria-current='page']");
    if (ouverte && ouverte.scrollIntoView) { ouverte.scrollIntoView({ block: "nearest", inline: "nearest" }); }
    var fermeture = racine.querySelector("[data-cs-lecteur-fermer]");
    var bascule = racine.querySelector("[data-cs-lecteur-bascule]");
    var retour = racine.querySelector("[data-cs-lecteur-retour]");
    if (fermeture) { fermeture.hidden = false; fermeture.addEventListener("click", fermer); }
    if (bascule) {
      bascule.hidden = false;
      bascule.querySelectorAll("[data-cs-lecteur-mode]").forEach(function (bouton) {
        bouton.addEventListener("click", function () {
          var mode = bouton.getAttribute("data-cs-lecteur-mode");
          ecrire(CLE_MODE, mode);
          appliquer(mode);
        });
      });
    }

    if (retour && etat.rang > 1) {
      retour.hidden = false;
      retour.textContent = "← " + (etat.precedent || "Revenir");
      retour.title = "Revenir à ce qui était affiché avant";
      retour.addEventListener("click", function () { window.history.back(); });
    }
    appliquer(etat.mode);
    marquerLaLigne();
  }

  function charger(href, page) {
    contenu.setAttribute("aria-busy", "true");
    return fetch(href + (href.indexOf("?") >= 0 ? "&" : "?") + "fragment=1", { credentials: "same-origin", headers: { "Accept": "text/html" } })
      .then(function (reponse) {
        if (!reponse.ok) { throw new Error("statut " + reponse.status); }
        return reponse.text();
      })
      .then(function (texte) {
        contenu.innerHTML = texte;
        contenu.removeAttribute("aria-busy");
        etat.actuel = { href: href, titre: "" };
        brancher();
        if (page && etat.lecteur) { etat.lecteur.allerPage(page, false); }

        var lecteur = contenu.querySelector("[data-cs-lecteur-racine]");
        if (lecteur) { lecteur.focus({ preventScroll: true }); }
      })
      .catch(function () { window.location.assign(href); });
  }

  var PARAMETRE = "lecteur";

  function adresseAvec(href) {
    var adresse = new URL(window.location.href);
    if (href) { adresse.searchParams.set(PARAMETRE, href); } else { adresse.searchParams.delete(PARAMETRE); }
    return adresse.pathname + adresse.search + adresse.hash;
  }

  function lecteurDeLAdresse() {
    var valeur = new URL(window.location.href).searchParams.get(PARAMETRE) || "";
    return /^\/lecteur(\?|$)/.test(valeur) ? valeur : "";
  }

  function sansPage(href) {
    try {
      var adresse = new URL(href, window.location.href);
      adresse.searchParams.delete("page");
      return adresse.pathname + adresse.search;
    } catch (erreur) { return href; }
  }

  function empiler(href, rang, precedent) {
    etat.rang = rang;
    etat.precedent = precedent;
    window.history.pushState({ csLecteur: href, rang: rang, precedent: precedent }, "", adresseAvec(href));
  }

  var minuteurPage = 0;
  function noterLaPage(n) {
    window.clearTimeout(minuteurPage);
    minuteurPage = window.setTimeout(function () {
      if (hote.hidden || !etat.actuel || !window.history.replaceState) { return; }
      var adresse = new URL(etat.actuel.href, window.location.href);
      if (adresse.searchParams.get("page") === String(n)) { return; }
      adresse.searchParams.set("page", String(n));
      var href = adresse.pathname + adresse.search;
      etat.actuel.href = href;
      var courant = window.history.state || {};
      window.history.replaceState({ csLecteur: href, rang: courant.rang || etat.rang, precedent: courant.precedent || etat.precedent }, "", adresseAvec(href));
    }, 400);
  }

  function ouvrirLeVolet() {
    hote.hidden = false;
    document.body.classList.add("cs-lecteur-ouvert");
    appliquer(lire(CLE_MODE, "tiroir"));
  }

  function ouvrir(href, declencheur) {

    if (declencheur && !hote.contains(declencheur)) { etat.origine = declencheur; }
    if (hote.hidden) {
      ouvrirLeVolet();
      etat.base = true;
      empiler(href, 1, "");
    } else if (!etat.actuel || sansPage(etat.actuel.href) !== sansPage(href)) {
      empiler(href, etat.rang + 1, etat.actuel ? etat.actuel.titre : "");
    }
    return charger(href, 0);
  }

  function rendreLAdresse() {
    var href = lecteurDeLAdresse();
    if (!href) { if (!hote.hidden) { fermerLaVue(); } return; }
    if (etroit.matches && hote.hidden) { return; }
    var enregistre = window.history.state || {};
    etat.rang = enregistre.rang || 1;
    etat.precedent = enregistre.precedent || "";
    if (hote.hidden) { ouvrirLeVolet(); }
    charger(href, 0);
  }

  function fermerLaVue() {
    hote.hidden = true;
    contenu.textContent = "";
    document.body.classList.remove("cs-lecteur-ouvert");
    document.body.removeAttribute("data-cs-lecteur-mode");
    etat.actuel = null; etat.lecteur = null; etat.rang = 0; etat.precedent = "";
    marquerLaLigne();
    if (etat.origine && document.contains(etat.origine)) { etat.origine.focus(); }
    etat.origine = null;
  }

  function fermer() {
    if (etat.base && etat.rang > 0 && window.history.state && window.history.state.csLecteur) {
      etat.base = false;
      window.history.go(-etat.rang);
      return;
    }
    if (lecteurDeLAdresse()) { window.history.replaceState(null, "", adresseAvec("")); }
    fermerLaVue();
  }

  function redimensionner() {
    var actif = null;
    function largeurSous(evenement) { return (window.innerWidth - evenement.clientX) / (window.innerWidth || 1) * 100; }
    poignee.addEventListener("pointerdown", function (evenement) {
      actif = evenement.pointerId;
      poignee.setPointerCapture(actif);
      document.body.classList.add("cs-lecteur-tire");
    });
    poignee.addEventListener("pointermove", function (evenement) {
      if (actif === evenement.pointerId) { appliquer(etat.mode, largeurSous(evenement)); }
    });
    function fin(evenement) {
      if (actif !== evenement.pointerId) { return; }
      actif = null;
      document.body.classList.remove("cs-lecteur-tire");
      ecrire(CLE_LARGEUR + etat.mode, String(appliquer(etat.mode, largeurSous(evenement)).toFixed(1)));
    }
    poignee.addEventListener("pointerup", fin);
    poignee.addEventListener("pointercancel", fin);

    poignee.addEventListener("keydown", function (evenement) {
      var pas = evenement.key === "ArrowLeft" ? 2 : evenement.key === "ArrowRight" ? -2 : 0;
      if (!pas) { return; }
      evenement.preventDefault();
      var courant = parseFloat(document.documentElement.style.getPropertyValue("--cs-lecteur-largeur")) || largeurDe(etat.mode);
      ecrire(CLE_LARGEUR + etat.mode, String(appliquer(etat.mode, courant + pas).toFixed(1)));
    });
  }

  if (pleinePage) {
    var racine = pleinePage.querySelector("[data-cs-lecteur-racine]");
    if (racine) { initialiser(racine); }
    return;
  }
  if (!hote || !contenu || !poignee || !window.fetch || !window.history.pushState || !window.URL) { return; }

  var etroit = window.matchMedia ? window.matchMedia("(max-width: 760px)") : { matches: false };

  redimensionner();
  window.addEventListener("resize", rangerLesZones);
  document.addEventListener("click", function (evenement) {
    var lien = evenement.target.closest && evenement.target.closest("a[data-cs-lecteur]");
    if (!lien || evenement.defaultPrevented || evenement.button !== 0
        || evenement.metaKey || evenement.ctrlKey || evenement.shiftKey || evenement.altKey) { return; }
    if (etroit.matches && hote.hidden) { return; }
    evenement.preventDefault();
    ouvrir(lien.getAttribute("href"), lien);
  });
  document.addEventListener("keydown", function (evenement) {
    if (evenement.key === "Escape" && !hote.hidden) { fermer(); }
  });
  window.addEventListener("resize", function () { if (!hote.hidden) { appliquer(etat.mode); } });

  var corps = document.getElementById("contenu");
  if (corps && window.MutationObserver) {
    new MutationObserver(function () { if (!hote.hidden) { marquerLaLigne(); } }).observe(corps, { childList: true, subtree: true });
  }

  window.addEventListener("popstate", rendreLAdresse);
  rendreLAdresse();
})();
