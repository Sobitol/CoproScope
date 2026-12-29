(function (w, d) {
  "use strict";
  var API = w.CSRechercheApi, P = w.CSRecherchePhrases, R = w.CSRechercheRendu;
  if (!API || !API.pret()) { return; }
  var VUE = "barre", RECENTS_AU_PLUS = 5;
  var S = { ouvert: false, q: "", pastilles: [], rep: null, erreur: "", indices: [], sel: "", cles: [], parCle: {}, menu: null, actions: null, avant: null, pile: [],
    choisis: {}, recents: [], filtresTapes: [], indice: "", statut: "", justePose: null, pasDePose: false, seq: 0, seqMenu: 0, seqAct: 0, ouvreur: null,
    enClair: false, enClairMot: "", repTexte: "", repDecalage: 0 };
  function $(id) { return d.getElementById(id); }
  function champ() { return $("cs-rech-champ"); }

  function somme(rep) { return rep.groupes.reduce(function (n, g) { return n + g.total; }, 0); }
  function auMoins(rep) { return rep.groupes.some(function (g) { return g.au_moins; }); }

  function corps() {
    var q = S.q.replace(/^\s+/, "");
    return S.pastilles.map(function (p) { return p.nom + ":" + p.valeur; }).concat(q ? [q] : []).join(" ");
  }
  function dire(pastilles) { return pastilles.map(function (p) { return "« " + p.libelle + " »"; }).join(" " + P.et + " "); }
  function lien(i) { return i > 0 && S.pastilles[i].nom === "type" && S.pastilles[i - 1].nom === "type" ? "ou" : "et"; }

  function panne(r) { return r.statut === 0 ? P.erreurReseau : P.refus(r.donnees); }

  function decalageDuTexte() {
    return S.pastilles.reduce(function (n, p) { return n + (p.nom + ":" + p.valeur).length + 1; }, 0) - (S.q.length - S.q.replace(/^\s+/, "").length);
  }

  function enClairTient() {
    if (S.enClair && S.q.trim().slice(0, S.enClairMot.length) !== S.enClairMot) { S.enClair = false; }
    return S.enClair;
  }
  function chercher() {
    enClairTient();
    var n = ++S.seq, texte = S.q.trim();
    S.indices = []; S.erreur = "";
    if (S.pile.length || !texte) { S.rep = null; S.filtresTapes = []; rendre(); return; }
    if (texte.replace(/\s/g, "").length >= 3) {
      API.poster({ vue: VUE, catalogue: "filtres", tape: texte }).then(function (r) {
        if (n === S.seq) { S.filtresTapes = r.ok && r.donnees ? r.donnees.entrees.slice(0, 4) : []; rendre(); }
      });
    } else { S.filtresTapes = []; }

    var envoye = corps(), decalage = decalageDuTexte();
    API.poster({ vue: VUE, q: envoye, frappe: true, en_clair: S.enClair }).then(function (r) {
      if (n !== S.seq) { return; }
      if (!r.ok || !r.donnees) { S.erreur = panne(r); S.rep = null; rendre(); return; }
      S.rep = r.donnees; S.repTexte = envoye; S.repDecalage = decalage;
      lireEnPastille(S.rep, n, function () {
        if (somme(S.rep) > 0 || S.rep.sous_le_seuil) { rendre(); return; }
        expliquerZero(texte).then(function (indices) { if (n === S.seq) { S.indices = indices; rendre(); } });
      });
    });
  }

  function lireEnPastille(rep, n, sinon) {
    var l = S.enClair ? null : (rep.lectures || []).filter(function (x) { return x.sorte === "type_en_mot"; })[0];
    if (!l) { sinon(); return; }
    var mot = S.repTexte.slice(l.debut, l.fin), v = champ().value, a = l.debut - S.repDecalage, b = l.fin - S.repDecalage;
    API.poster({ vue: VUE, catalogue: "filtres", tape: mot, valide: true }).then(function (r) {
      if (n !== S.seq) { return; }
      var e = r.ok && r.donnees && r.donnees.pose ? r.donnees.entrees.filter(function (x) { return x.id === r.donnees.pose; })[0] : null;
      if (!e || e.non_renseigne || !e.envoi || champ().value !== v || v.slice(a, b) !== mot) { sinon(); return; }
      champ().value = (v.slice(0, a) + v.slice(b)).replace(/^\s+/, "");
      inserer({ id: e.id, alias: e.alias, alias_affiche: e.alias_affiche, libelle: e.libelle, nom: e.envoi.nom, valeur: e.envoi.valeur, tape: mot + " ", deMot: mot });
      S.q = champ().value; S.sel = ""; chercher();
    });
  }

  function rendreLeMot(mot) { var c = champ(); c.value = mot + " " + c.value.replace(/^\s+/, ""); S.q = c.value; }

  var ETATS_LUS = { lue: true, vide: true };
  function lues(rep) {
    var titres = {};
    rep.groupes.forEach(function (g) { titres[g.type] = g.titre; });
    return rep.sources.filter(function (s) { return ETATS_LUS[s.etat] && titres[s.type] && !direNonLue(s.type); }).map(function (s) { return titres[s.type]; });
  }

  function direNonLue(type) {
    return !!S.rep && S.rep.sources.some(function (x) { return x.type === type && !!P.sourceRendue("x", x.etat); });
  }

  function expliquerZero(texte) {
    var mots = texte.split(/\s+/).filter(function (m) { return m && !/^[^\s:]+:\S*$/.test(m); }), indices = [];
    var sansP = S.pastilles.length && mots.length ? API.poster({ vue: VUE, q: texte, frappe: true, en_clair: S.enClair }) : Promise.resolve(null);
    return sansP.then(function (r) {
      var sans = r && r.donnees && !r.donnees.sous_le_seuil ? somme(r.donnees) : 0;
      if (sans) { indices.push({ texte: P.zeroAvec(dire(S.pastilles), sans), retirer: P.retirer(S.pastilles.length) }); return null; }

      var base = r && r.donnees && r.donnees.sources.length ? r.donnees : S.rep;

      var places = S.rep.cas_vide === "rien_trouve" && S.rep.mots_sans_reponse ? S.rep.mots_sans_reponse : [];
      if (places.length) { indices.push(P.motSansReponse(places.map(function (p) { return S.repTexte.slice(p.debut, p.fin); }), lues(base))); return null; }

      if (S.rep.cherche) { if (S.rep.cas_vide === "rien_trouve") { indices.push(P.combinaisonSansReponse); } return null; }
      if (mots.length === 1 && S.rep.cas_vide === "rien_trouve") { indices.push(P.motSansReponse([mots[0]], lues(base))); return null; }
      if (mots.length < 2) { return null; }
      return Promise.all(mots.map(function (m) {
        return API.poster({ vue: VUE, q: m, frappe: true, en_clair: true }).then(function (x) { return { mot: m, d: x.donnees }; });
      })).then(function (rendus) {
        var nulles = rendus.filter(function (x) { return x.d && !x.d.sous_le_seuil && somme(x.d) === 0; });
        var nulle = nulles.map(function (x) { return x.mot; });
        var attend = rendus.filter(function (x) { return x.d && x.d.sous_le_seuil; }).map(function (x) { return x.mot; });
        indices.push(nulle.length ? P.motSansReponse(nulle, lues(nulles[0].d)) : (attend.length ? P.motQuiAttend(attend[0]) : P.aucunePorteTous));
      });
    }).then(function () { return indices; });
  }

  function enCours(texte) {
    var m = /(^|\s)([\/§])([^\s\/§]*)( ?)$/.exec(texte);
    if (!m || (m[4] && m[2] === "/")) { return null; }
    return { debut: m.index + m[1].length, car: m[2], quoi: m[3], espace: !!m[4] };
  }
  function surSaisie() {
    var c = champ(), v = c.value, sansPose = S.pasDePose, jp = S.justePose;
    S.pasDePose = false; S.justePose = null; S.seqMenu++; S.statut = "";
    if (S.actions) {
      if (v.charAt(0) === "$") { S.actions.tape = v.slice(1); S.sel = ""; chargerActions(); } else { fermerActions(); }
      return;
    }

    if (jp && v.length === jp.apres.length + 1 && v.slice(0, jp.apres.length) === jp.apres && !/[\s\/§]/.test(v.slice(-1)) && S.pastilles.some(function (p) { return p === jp.p; })) {
      S.pastilles = S.pastilles.filter(function (p) { return p !== jp.p; });
      c.value = jp.avant + jp.tape + v.slice(-1);
      surSaisie();
      return;
    }
    S.indice = "";
    if (!v.trim()) { S.enClair = false; }
    var j = enCours(v);
    if (j) { S.q = v.slice(0, j.debut).replace(/\s+$/, ""); interroger(j, v, sansPose); return; }
    S.menu = null; S.q = v; S.sel = "";
    chercher();
  }
  function interroger(j, v, sansPose) {
    var n = S.seqMenu;
    API.poster({ vue: VUE, catalogue: "filtres", tape: j.quoi, valide: j.espace }).then(function (r) {
      if (n !== S.seqMenu || !S.ouvert || S.actions || champ().value !== v) { return; }
      if (!r.ok || !r.donnees) { S.menu = null; S.indice = panne(r); rendre(); return; }
      var rep = r.donnees, pose = rep.pose && j.car === "§" && !sansPose ? rep.entrees.filter(function (e) { return e.id === rep.pose; })[0] : null;
      if (pose) { poserParFrappe(pose, j, v); return; }
      if (j.espace) { S.menu = null; S.q = v; chercher(); return; }
      S.menu = { entrees: rep.entrees, car: j.car, quoi: j.quoi }; S.sel = ""; rendre();
    });
  }
  function inserer(p) {
    var dernier = -1;
    S.pastilles.forEach(function (x, i) { if (x.nom === p.nom) { dernier = i; } });
    if (dernier < 0) { S.pastilles.push(p); } else { S.pastilles.splice(dernier + 1, 0, p); }
  }

  function poser(e, jeton) {
    var c = champ();
    if (e.non_renseigne || !e.envoi) { S.indice = P.pourquoiNonRenseigne(e.raison); rendre(); return null; }
    if (jeton) { c.value = c.value.slice(0, jeton.debut).replace(/\s+$/, ""); }
    var p = S.pastilles.filter(function (x) { return x.id === e.id; })[0];
    if (!p) { p = { id: e.id, alias: e.alias, alias_affiche: e.alias_affiche, libelle: e.libelle, nom: e.envoi.nom, valeur: e.envoi.valeur, tape: jeton ? jeton.car + jeton.quoi : "" }; inserer(p); }
    S.menu = null; S.q = c.value; S.sel = ""; S.indice = "";
    chercher();
    return p;
  }
  function poserParFrappe(e, j, v) {
    var avant = v.slice(0, j.debut), p = poser(e, j);
    if (p) { S.justePose = { p: p, tape: j.car + j.quoi, avant: avant, apres: champ().value }; }
  }
  function retirerPastille(p) {
    S.pastilles = S.pastilles.filter(function (x) { return x !== p; }); S.sel = "";
    if (p.deMot) { rendreLeMot(p.deMot); S.enClair = true; S.enClairMot = p.deMot; }
    chercher(); champ().focus();
  }

  function nbChoisis() { return Object.keys(S.choisis).length; }
  function ouvrirActions() {
    var cible = S.parCle[S.sel];
    if (S.actions || S.menu || (!nbChoisis() && !(cible && cible.res))) { return; }
    S.avant = { texte: champ().value, sel: S.sel, pastilles: S.pastilles.slice() };
    S.actions = { tape: "", entrees: [], pret: false, cible: S.sel, res: cible && cible.res ? cible.res : null }; S.statut = "";
    champ().value = "$";
    chargerActions();
  }
  function chargerActions() {
    var n = ++S.seqAct;
    API.poster({ vue: VUE, catalogue: "actions", tape: S.actions.tape }).then(function (r) {
      if (n !== S.seqAct || !S.actions) { return; }
      S.actions.entrees = r.ok && r.donnees ? r.donnees.entrees : []; S.actions.erreur = r.ok && r.donnees ? "" : panne(r); S.actions.pret = true; rendre();
    });
    rendre();
  }
  function fermerActions() {
    var a = S.avant || { texte: "", sel: "", pastilles: S.pastilles };
    var cible = S.actions ? S.actions.cible : a.sel;
    S.actions = null; S.avant = null; S.statut = ""; S.seqAct++;
    champ().value = a.texte; S.q = a.texte; S.pastilles = a.pastilles; S.sel = a.sel || cible;
    rendre();
  }
  function lancer(a) {
    var res = nbChoisis() ? null : S.actions.res;
    if (nbChoisis() === 1) { res = S.choisis[Object.keys(S.choisis)[0]]; }
    if (a.id !== "ouvrir") { return; }
    if (!res) { S.statut = nbChoisis() > 1 ? P.actionUneSeule : P.pasDeLien; rendre(); return; }
    ouvrirFiche(res);
  }
  function synthese() {
    var cles = Object.keys(S.choisis);
    if (!cles.length) { var c = S.actions.res; return c ? c.libelle + (c.detail ? " · " + c.detail : "") : ""; }
    var par = {};
    cles.forEach(function (k) { var t = S.choisis[k].titre; par[t] = (par[t] || 0) + 1; });
    return cles.length + " choisis (" + Object.keys(par).map(function (t) { return t + " : " + par[t]; }).join(", ") + ")";
  }

  function ouvrir() {
    if (S.ouvert) { return; }
    S.ouvert = true; S.ouvreur = d.activeElement; S.sel = ""; S.indice = "";
    $("cs-rech").hidden = false; $("cs-rech-voile").hidden = false;
    rendre(); champ().focus();
  }
  function fermer() {
    S.ouvert = false; S.q = ""; S.enClair = false; S.pastilles = []; S.rep = null; S.pile = []; S.choisis = {}; S.menu = null; S.actions = null; S.avant = null; S.indice = ""; S.statut = ""; S.indices = [];
    S.seq++; S.seqMenu++; S.seqAct++;
    $("cs-rech").hidden = true; $("cs-rech-voile").hidden = true; champ().value = "";
    var o = S.ouvreur; S.ouvreur = null;
    if (o && o.focus && d.contains(o) && !o.hasAttribute("data-recherche-ouvre")) { o.focus(); }
  }
  function ouvrirFiche(res) {
    if (!res.lien) { S.statut = P.pasDeLien; rendre(); return; }
    S.recents = [res].concat(S.recents.filter(function (x) { return x.id !== res.id; })).slice(0, RECENTS_AU_PLUS);
    if (API.ouvrir(res.lien)) { fermer(); }
  }
  function rebondir() {
    var cible = S.parCle[S.sel];
    if (!cible || !cible.res || S.menu || S.actions) { return; }
    S.pile.push({ id: cible.res.id, type: cible.res.type, libelle: cible.res.libelle, q: S.q, pastilles: S.pastilles, sel: S.sel });
    S.q = ""; S.enClair = false; S.pastilles = []; S.rep = null; S.sel = ""; S.choisis = {}; champ().value = "";
    S.seq++; rendre();
  }
  function revenir(jusque) {
    var p = null;
    while (S.pile.length > jusque) { p = S.pile.pop(); }
    if (!p) { return; }
    S.q = p.q; S.pastilles = p.pastilles; champ().value = p.q; S.sel = p.sel;
    chercher();
  }
  function choisir(cle) { var x = S.parCle[cle]; if (!x || !x.res) { return; } if (S.choisis[cle]) { delete S.choisis[cle]; } else { S.choisis[cle] = x.res; } rendre(); }
  function toutChoisir() {
    S.cles.forEach(function (k) { if (S.parCle[k] && S.parCle[k].res) { S.choisis[k] = S.parCle[k].res; } });
    rendre(); ouvrirActions();
  }

  function poserTape(e) { var c = champ(); c.value = ""; S.q = ""; S.filtresTapes = []; poser(e, null); }
  var gestesFiltres = { survol: function (cle) { if (S.sel !== cle) { S.sel = cle; S.survol = true; rendre(); } }, poser: poserTape };
  var gestes = { survol: function (cle) { if (S.sel !== cle) { S.sel = cle; S.survol = true; rendre(); } }, ouvrir: ouvrirFiche, choisir: choisir, poser: function (e) { poser(e, enCours(champ().value)); },
    lancer: lancer };

  function rendre() {
    if (!S.ouvert) { return; }
    var liste = $("cs-rech-liste"), synth = $("cs-rech-synthese"), compte = "";
    liste.replaceChildren(); synth.replaceChildren(); synth.hidden = true; S.cles = []; S.parCle = {};
    R.pastilles($("cs-rech-pastilles"), S.pastilles, retirerPastille, S.pastilles.map(function (p, i) { return lien(i); }));
    R.fil($("cs-rech-fil"), S.pile, function () { revenir(0); }, function (i) { revenir(i + 1); });
    champ().placeholder = S.pile.length ? P.champRebond : P.champ;
    if (S.actions) { compte = rendreActions(liste, synth); } else if (S.menu) { compte = rendreMenu(liste); } else { compte = rendreResultats(liste, synth); }
    $("cs-rech-compte").textContent = compte;

    if (!S.parCle[S.sel]) { S.sel = S.cles.filter(function (c) { return !S.parCle[c].enClairDe && !S.parCle[c].aussiMot; })[0] || S.cles[0] || ""; }
    var cur = S.sel ? $("cs-rech-o-" + S.sel) : null;
    if (cur) { cur.setAttribute("aria-selected", "true"); champ().setAttribute("aria-activedescendant", cur.id); if (!S.survol && cur.scrollIntoView) { cur.scrollIntoView({ block: "nearest" }); } } else { champ().removeAttribute("aria-activedescendant"); }
    S.survol = false;
    rendreVolet(); rendrePied();
  }
  function ajouterLigne(liste, cle, noeud, donnees) { S.cles.push(cle); S.parCle[cle] = donnees; liste.appendChild(noeud); }
  function rendreResultats(liste, synth) {
    var texte = S.q.trim(), rep = S.rep, compte = "";
    if (S.indice) { liste.appendChild(R.indice(S.indice)); }
    if (S.statut) { liste.appendChild(R.indice(S.statut)); }
    if (S.erreur) { liste.appendChild(R.indice(S.erreur, { role: "alert" })); }

    var devant = S.pastilles.map(function (p, i) { return (i ? " " + (lien(i) === "ou" ? P.ou : P.et) + " " : "") + p.libelle; }).join("");
    var calcule = rep && rep.cherche && rep.cherche.arbre ? P.regroupement(rep.cherche.arbre, S.repTexte, devant) : "";
    if (S.pastilles.length > 1 || (calcule && !S.pile.length)) {
      var phrase = calcule || devant;

      if (!calcule) { texte.split(/\s+/).filter(Boolean).forEach(function (m) { phrase += " " + P.et + " « " + m + " »"; }); }
      synth.hidden = false; synth.appendChild(R.el("span", { "class": "cs-rech-ctx" }, P.cherche)); synth.appendChild(R.el("b", null, phrase));
    }
    if (S.pile.length) { liste.appendChild(R.indice(P.rebondRien)); return ""; }
    if (!texte && !S.pastilles.length) { return rendreRecents(liste); }
    if (!texte) { liste.appendChild(R.indice(P.filtreSeul)); return ""; }
    S.indices.forEach(function (x) {
      if (typeof x === "string") { liste.appendChild(R.indice(x)); return; }
      var cle = "retirer";
      var noeud = R.el("div", { "class": "cs-rech-indice cs-rech-ligne", role: "option", id: "cs-rech-o-" + cle, onclick: function () { S.pastilles = []; chercher(); } }, x.texte, R.el("b", null, x.retirer));
      ajouterLigne(liste, cle, noeud, { retirer: true });
    });
    if (S.filtresTapes.length) {
      liste.appendChild(R.groupe("Filtres", S.filtresTapes.length));
      S.filtresTapes.forEach(function (e) { var cle = "f:" + e.id; ajouterLigne(liste, cle, R.entree(e, cle, {}, gestesFiltres), { filtre: e }); });
    }
    if (!rep) { return ""; }
    if (rep.coupee) { liste.appendChild(R.indice(P.coupee)); }
    if (rep.plus_lente) { liste.appendChild(R.indice(P.plusLente)); }
    var titres = {};
    rep.groupes.forEach(function (g) { titres[g.type] = g.titre; });
    rep.sources.forEach(function (s) { var dit = P.sourceRendue(titres[s.type] || "", s.etat); if (dit && titres[s.type]) { liste.appendChild(R.indice(dit)); } });
    lecturesDites(liste, rep, titres);
    ((rep.cherche && rep.cherche.dits) || []).forEach(function (l) {
      liste.appendChild(R.indice(P.dit(l.sorte, S.repTexte.slice(l.debut, l.fin), l.a_venir), { "data-dit": l.sorte }));
    });
    rep.groupes.forEach(function (g) {
      if (!g.resultats.length) { return; }
      liste.appendChild(R.groupe(g.titre, (g.au_moins ? "au moins " : "") + g.total));
      g.resultats.forEach(function (res) {
        var cle = "r:" + res.id;
        ajouterLigne(liste, cle, R.ligne(res, cle, { choisi: !!S.choisis[cle] }, gestes), { res: Object.assign({ titre: g.titre }, res), titre: g.titre });
      });
      if (g.total > g.resultats.length) { liste.appendChild(R.indice(P.resteNonMontre(g.total - g.resultats.length, g.titre, g.au_moins), { "class": "cs-rech-indice cs-rech-autres" })); }
    });
    var n = somme(rep);
    if (!n) {
      if (!S.indices.length) { liste.appendChild(R.indice(P.casVide(rep.cas_vide))); }
      return "";
    }
    if (rep.cas_vide === "approchants_seulement") { liste.appendChild(R.indice(P.casVide(rep.cas_vide))); }
    if (rep.groupes.some(function (g) { return g.approchants_coupes; })) { liste.appendChild(R.indice(P.approchantsCoupes)); }
    compte = n === 1 && !auMoins(rep) ? P.unResultat : P.resultats(n, auMoins(rep));
    return compte;
  }

  function ligneAChoisir(liste, cle, phrase, geste, donnees, etiquette, attrs) {
    var noeud = R.el("div", Object.assign({ "class": "cs-rech-indice cs-rech-ligne", role: "option", id: "cs-rech-o-" + cle, onclick: geste }, attrs || {}), phrase, R.el("b", null, etiquette));
    ajouterLigne(liste, cle, noeud, donnees);
  }
  function lecturesDites(liste, rep, titres) {
    (rep.lectures || []).forEach(function (l, i) {
      var phrase = P.lu(l.sorte, S.repTexte.slice(l.debut, l.fin), P.nomsDe(l, titres)), mot = S.repTexte.slice(l.debut, l.fin);
      if (!phrase) { return; }
      if (l.sorte !== "type_en_mot") { liste.appendChild(R.indice(phrase, { "data-lecture": l.sorte })); return; }
      ligneAChoisir(liste, "lecture:" + i, phrase, function () { defaireLaLecture(mot); }, { enClairDe: mot }, P.annulerLecture, { "data-lecture": l.sorte });
    });
    (rep.propositions || []).forEach(function (l) {
      var phrase = P.propose(l.sorte, S.repTexte.slice(l.debut, l.fin), P.nomsDe(l, titres));
      if (phrase) { liste.appendChild(R.indice(phrase, { "data-proposition": l.sorte })); }
    });
    S.pastilles.filter(function (p) { return p.deMot; }).forEach(function (p) {
      ligneAChoisir(liste, "aussi:" + p.id, "", function () { chercherAussiCommeMot(p); }, { aussiMot: p }, P.aussiMot(p.deMot), { "data-lecture": "aussi_mot" });
    });
  }

  function defaireLaLecture(mot) { S.enClair = true; S.enClairMot = mot; S.sel = ""; chercher(); champ().focus(); }

  function chercherAussiCommeMot(p) { rendreLeMot(p.deMot); p.deMot = null; S.sel = ""; chercher(); champ().focus(); }
  function rendreRecents(liste) {
    if (!S.recents.length) { liste.appendChild(R.indice(P.recentsVides)); return ""; }
    liste.appendChild(R.groupe(P.recents, S.recents.length));
    S.recents.forEach(function (res) {
      var cle = "r:" + res.id;
      ajouterLigne(liste, cle, R.ligne(res, cle, { choisi: false }, gestes), { res: res, titre: res.titre || "" });
    });
    return "";
  }
  function rendreMenu(liste) {
    var m = S.menu, ordre = [], par = {};
    if (S.indice) { liste.appendChild(R.indice(S.indice)); }
    m.entrees.forEach(function (e) { if (!par[e.groupe]) { par[e.groupe] = []; ordre.push(e.groupe); } par[e.groupe].push(e); });
    ordre.forEach(function (g) {
      liste.appendChild(R.groupe(P.groupes[g] || "", par[g].length, g === "modele" ? R.el("span", { "class": "cs-rech-propose" }, P.nonRenseigne) : null));
      var grille = R.el("div", { "class": "cs-rech-grille" });
      par[g].forEach(function (e) { var cle = "e:" + e.id; ajouterLigne(grille, cle, R.entree(e, cle, {}, gestes), { entree: e }); });
      liste.appendChild(grille);
    });
    if (!m.entrees.length) { liste.appendChild(R.indice(P.aucunFiltre)); }
    return m.entrees.length + " " + P.filtres;
  }
  function rendreActions(liste, synth) {
    var a = S.actions;
    synth.hidden = false; synth.appendChild(R.el("span", { "class": "cs-rech-ctx" }, P.agirSur)); synth.appendChild(R.el("b", null, synthese()));
    if (S.statut) { liste.appendChild(R.indice(S.statut)); }
    liste.appendChild(R.groupe("Actions", a.pret ? a.entrees.length : null));
    if (a.erreur) { liste.appendChild(R.indice(a.erreur, { role: "alert" })); } else if (a.pret && !a.entrees.length) { liste.appendChild(R.indice(P.aucuneAction)); }
    var grille = R.el("div", { "class": "cs-rech-grille cs-rech-grille-actions" });
    a.entrees.forEach(function (x) { var cle = "a:" + x.id; ajouterLigne(grille, cle, R.action(x, cle, {}, gestes), { action: x }); });
    liste.appendChild(grille);
    if (a.pret && a.entrees.length) { liste.appendChild(R.indice(P.aucuneActionDeplus)); }
    return "";
  }
  function rendreVolet() {
    var v = $("cs-rech-volet"), cur = S.parCle[S.sel], res = S.actions ? S.actions.res : (cur && cur.res);
    if (S.actions && !res) { var k = Object.keys(S.choisis)[0]; res = k ? S.choisis[k] : null; }
    v.hidden = !res || !!S.menu;
    if (!v.hidden) { R.volet(v, res, res.titre || (cur && cur.titre) || ""); }
  }
  function rendrePied() {
    var cle = S.actions ? "actions" : (S.menu ? "menu" : (S.pile.length ? "rebond" : "liste")), pied = $("cs-rech-pied");
    pied.replaceChildren.apply(pied, R.touches(P.touches[cle]));
  }

  function colonnes() {
    var g = $("cs-rech-liste").querySelector(".cs-rech-grille");
    return g && w.getComputedStyle ? Math.max(1, w.getComputedStyle(g).gridTemplateColumns.split(" ").filter(Boolean).length) : 1;
  }
  function bouger(pas) {
    var i = S.cles.findIndex(function (k) { return k === S.sel; });
    S.sel = S.cles[Math.max(0, Math.min(S.cles.length - 1, i + pas))] || S.sel;
    rendre();
  }
  function surTouche(ev) {
    var c = ev.currentTarget, k = ev.key, grille = !!(S.menu || S.actions);
    if (k === "$" && !S.actions && !S.menu && (nbChoisis() || (S.parCle[S.sel] && S.parCle[S.sel].res))) { ev.preventDefault(); ouvrirActions(); return; }
    if (k === "ArrowDown" || k === "ArrowUp") { ev.preventDefault(); bouger((k === "ArrowDown" ? 1 : -1) * (grille ? colonnes() : 1)); return; }
    if (grille && (k === "ArrowRight" || k === "ArrowLeft")) { ev.preventDefault(); bouger(k === "ArrowRight" ? 1 : -1); return; }
    if (k === "ArrowRight" && !grille && c.selectionStart === c.value.length && S.parCle[S.sel] && S.parCle[S.sel].res) { ev.preventDefault(); ouvrirActions(); return; }
    if (k === "Tab") {
      ev.preventDefault();
      if (S.actions) { return; }
      if (S.menu) { var e = (S.parCle[S.sel] || {}).entree; if (e) { poser(e, enCours(c.value)); } return; }
      if (ev.shiftKey) { revenir(S.pile.length - 1); } else { rebondir(); }
      return;
    }
    if (k === "Backspace" && !c.value && S.pastilles.length && !S.actions) {
      ev.preventDefault();
      var p = S.pastilles.pop(); S.sel = ""; S.justePose = null;
      if (p.tape) { c.value = p.tape.slice(0, -1); S.pasDePose = true; surSaisie(); } else { S.q = ""; chercher(); }
      return;
    }
    if (k === "Escape") {
      ev.preventDefault();
      if (S.actions) { fermerActions(); return; }
      if (S.menu) { var j = enCours(c.value); if (j) { c.value = c.value.slice(0, j.debut).replace(/\s+$/, ""); } S.menu = null; surSaisie(); return; }
      if (nbChoisis()) { S.choisis = {}; rendre(); return; }
      fermer(); return;
    }
    if (k === "Enter") { ev.preventDefault(); entree(ev); }
  }
  function entree(ev) {
    var cur = S.parCle[S.sel] || {};
    if (S.actions) { if (cur.action) { lancer(cur.action); } return; }
    if (S.menu) { if (cur.entree) { poser(cur.entree, enCours(champ().value)); } return; }
    if (ev.ctrlKey || ev.metaKey) { toutChoisir(); return; }
    if (cur.filtre) { poserTape(cur.filtre); return; }
    if (cur.retirer) { S.pastilles = []; chercher(); return; }
    if (cur.enClairDe) { defaireLaLecture(cur.enClairDe); return; }
    if (cur.aussiMot) { chercherAussiCommeMot(cur.aussiMot); return; }
    if (ev.shiftKey && cur.res) { choisir(S.sel); return; }
    if (cur.res) { ouvrirFiche(cur.res); }
  }

  function brancher() {
    var c = champ(), palette = $("cs-rech");
    if (!c || !palette) { return; }
    c.addEventListener("input", surSaisie);
    c.addEventListener("keydown", surTouche);
    palette.addEventListener("mousedown", function (ev) { if (ev.target.tagName !== "INPUT") { ev.preventDefault(); } });
    $("cs-rech-voile").addEventListener("click", fermer);
    d.addEventListener("keydown", function (ev) { if ((ev.ctrlKey || ev.metaKey) && (ev.key === "k" || ev.key === "K")) { ev.preventDefault(); ouvrir(); } });
    Array.prototype.forEach.call(d.querySelectorAll("[data-recherche-ouvre]"), function (declencheur) {
      declencheur.addEventListener("focus", ouvrir);
      declencheur.addEventListener("click", ouvrir);
    });
  }
  w.CSRechercheBarre = { ouvrir: ouvrir, fermer: fermer, etat: S };
  if (d.readyState === "loading") { d.addEventListener("DOMContentLoaded", brancher); } else { brancher(); }
}(window, document));
