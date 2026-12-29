(function (w, d) {
  "use strict";
  var P = w.CSRecherchePhrases;
  function el(balise, attrs) {
    var noeud = d.createElement(balise), i, enfants = Array.prototype.slice.call(arguments, 2);
    Object.keys(attrs || {}).forEach(function (cle) {
      var valeur = attrs[cle];
      if (valeur === null || valeur === undefined || valeur === false) { return; }
      if (cle.slice(0, 2) === "on") { noeud.addEventListener(cle.slice(2), valeur); } else { noeud.setAttribute(cle, valeur === true ? "" : String(valeur)); }
    });
    for (i = 0; i < enfants.length; i++) { ajouter(noeud, enfants[i]); }
    return noeud;
  }
  function ajouter(noeud, enfant) {
    if (enfant === null || enfant === undefined || enfant === false) { return; }
    if (Array.isArray(enfant)) { enfant.forEach(function (x) { ajouter(noeud, x); }); return; }
    noeud.appendChild(enfant.nodeType ? enfant : d.createTextNode(String(enfant)));
  }
  function kbd(texte) { return el("kbd", null, texte); }
  function touches(paires) {
    return paires.map(function (p) { return el("span", null, kbd(p[0]), " ", p[1]); });
  }
  function groupe(titre, n, marque) { return el("div", { "class": "cs-rech-groupe", role: "presentation" }, titre, n === null ? null : el("b", null, String(n)), marque || null); }
  function indice(texte, attrs) { return el("div", Object.assign({ "class": "cs-rech-indice", role: "status" }, attrs || {}), texte); }
  function repere(type) { return el("span", { "class": "cs-rech-repere", "data-type": type, "aria-hidden": "true" }); }

  function segments(libelle, places) {
    var morceaux = [], fin = 0, i;
    if (!Array.isArray(places) || !places.length) { return libelle; }
    for (i = 0; i < places.length; i++) {
      if (!Array.isArray(places[i]) || places[i][0] < fin || places[i][1] <= places[i][0] || places[i][1] > libelle.length) { return libelle; }
      morceaux.push(libelle.slice(fin, places[i][0]), el("mark", null, libelle.slice(places[i][0], places[i][1])));
      fin = places[i][1];
    }
    morceaux.push(libelle.slice(fin));
    return morceaux;
  }

  function ligne(res, cle, etat, gestes) {
    return el("div", { "class": "cs-rech-ligne" + (etat.choisi ? " is-choisi" : ""), role: "option", id: "cs-rech-o-" + cle, "data-cle": cle, "aria-selected": etat.sel ? "true" : "false",
      onmousedown: function (ev) { ev.preventDefault(); }, onmousemove: function () { gestes.survol(cle); }, onclick: function () { gestes.ouvrir(res); } },
      el("span", { "class": "cs-rech-coche", "aria-hidden": "true", onclick: function (ev) { ev.stopPropagation(); gestes.choisir(cle); } }, etat.choisi ? "✓" : ""),
      repere(res.type), el("span", { "class": "cs-rech-nom", title: res.libelle }, segments(res.libelle, res.surlignage)),
      res.approchant ? el("span", { "class": "cs-rech-proche" }, "proche") : null,
      el("span", { "class": "cs-rech-ctx" }, res.detail || ""));
  }

  function entree(e, cle, etat, gestes) {
    var corps = [e.alias_affiche === false ? null : kbd("/" + e.alias), el("span", { "class": "cs-rech-nom" }, e.libelle)];
    if (e.nombre !== null && e.nombre !== undefined) { corps.push(el("span", { "class": "cs-rech-ctx" }, String(e.nombre))); }
    if (e.non_renseigne) { corps.push(el("span", { "class": "cs-rech-propose" }, P.nonRenseigne)); }
    return el("div", { "class": "cs-rech-ligne cs-rech-entree" + (e.non_renseigne ? " is-propose" : ""), role: "option", id: "cs-rech-o-" + cle, "data-cle": cle,
      "aria-selected": etat.sel ? "true" : "false", title: e.non_renseigne ? P.pourquoiNonRenseigne(e.raison) : null,
      onmousedown: function (ev) { ev.preventDefault(); }, onmousemove: function () { gestes.survol(cle); }, onclick: function () { gestes.poser(e); } }, corps);
  }
  function action(a, cle, etat, gestes) {
    return el("div", { "class": "cs-rech-ligne cs-rech-entree", role: "option", id: "cs-rech-o-" + cle, "data-cle": cle, "aria-selected": etat.sel ? "true" : "false",
      onmousedown: function (ev) { ev.preventDefault(); }, onmousemove: function () { gestes.survol(cle); }, onclick: function () { gestes.lancer(a); } },
      el("span", { "class": "cs-rech-nom" }, a.libelle), a.aide ? el("span", { "class": "cs-rech-ctx" }, a.aide) : null);
  }

  function pastilles(conteneur, liste, retirer, liens) {
    conteneur.replaceChildren();
    liste.forEach(function (p, i) {
      if (i > 0) { conteneur.appendChild(el("span", { "class": "cs-rech-lien-" + liens[i], "aria-hidden": "true" }, liens[i] === "ou" ? P.ou : P.et)); }
      conteneur.appendChild(el("span", { "class": "cs-rech-pastille" }, p.alias_affiche === false ? null : kbd(p.alias), p.libelle,
        el("button", { type: "button", "class": "cs-rech-retirer", "aria-label": "Retirer le filtre " + p.libelle, onmousedown: function (ev) { ev.preventDefault(); }, onclick: function () { retirer(p); } }, "×")));
    });
  }
  function fil(conteneur, pile, versLaRacine, versLeCran) {
    conteneur.replaceChildren();
    if (!pile.length) { conteneur.hidden = true; return; }
    conteneur.hidden = false;
    conteneur.appendChild(el("button", { type: "button", "class": "cs-rech-fil-pas is-racine", onclick: versLaRacine }, "Tout"));
    pile.forEach(function (p, i) {
      conteneur.appendChild(el("span", { "class": "cs-rech-fil-sep", "aria-hidden": "true" }, "›"));
      conteneur.appendChild(el("button", { type: "button", "class": "cs-rech-fil-pas", title: p.libelle, onclick: function () { versLeCran(i); } }, repere(p.type), p.libelle));
    });
  }

  function volet(noeud, res, titreDuGroupe) {
    noeud.replaceChildren();
    noeud.appendChild(el("h3", null, res.libelle));
    noeud.appendChild(el("p", null, repere(res.type), titreDuGroupe));
    if (res.detail) { noeud.appendChild(el("p", { "class": "cs-rech-volet-val" }, res.detail)); }
    if (res.raisons && res.raisons.length) {
      noeud.appendChild(el("ul", { "class": "cs-rech-volet-raisons" }, res.raisons.map(function (r) { return el("li", null, P.trouveDans(r.champ, r.mode)); })));
    }

    if (res.type === "ticket") {
      P.ticketNonRenseigne.forEach(function (l) {
        noeud.appendChild(el("p", { "class": "cs-rech-volet-val cs-rech-volet-nr", "data-volet": l[1] }, l[0] + " : ", el("i", null, P.nonRenseigne)));
      });
    }
    if (res.approchant) { noeud.appendChild(el("p", null, "Réponse proche, pas exacte.")); }
    noeud.appendChild(el("p", { "class": "cs-rech-volet-pied" }, kbd("Entrée"), " ouvrir · ", kbd("Tab"), " rebondir · ", kbd("$"), " agir"));
  }
  w.CSRechercheRendu = { el: el, segments: segments, kbd: kbd, touches: touches, groupe: groupe, indice: indice, repere: repere, ligne: ligne, entree: entree, action: action,
    pastilles: pastilles, fil: fil, volet: volet };
}(window, document));
