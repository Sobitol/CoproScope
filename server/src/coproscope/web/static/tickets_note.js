(function (w, d) {
  "use strict";
  var M = w.CSNoteModele, N = w.CSNotePhrases, LISTE = w.CSNoteListe;

  var ID = { tache: "une_tache", enregistrer: "tout_choisir_ou_enregistrer", barre: "ouvrir_la_recherche" };

  function amorcer() {
    var R = w.CSRechercheRendu, fen = d.getElementById("fenetre-note"), blob = d.getElementById("note-donnees");
    if (!fen || !blob || !M || !N || !LISTE || !R) { return; }
    var ta = fen.querySelector("textarea[name=texte]"), form = fen.querySelector("form"), D;
    if (!ta || !form) { return; }
    try { D = JSON.parse(blob.textContent); } catch (erreur) { return; }
    var CMD = {}, NAT = {};
    D.commandes.forEach(function (c) { CMD[c.id] = c; });
    D.natures.forEach(function (n) { NAT[n.code] = n; });

    var champ = R.el("span", { "class": "note-champ" }), mir = R.el("span", { "class": "note-miroir", "aria-hidden": "true" });
    ta.parentNode.insertBefore(champ, ta); champ.appendChild(mir); champ.appendChild(ta);
    var barre = R.el("div", { "class": "note-barre", role: "toolbar", "aria-label": N.barre });
    var pastilles = R.el("ul", { "class": "note-pastilles", "aria-label": N.pastilles });
    var racine = R.el("div", { "class": "note-liste", hidden: true });
    var statut = R.el("p", { "class": "note-statut", role: "status" });
    var abandon = R.el("p", { "class": "note-abandon", role: "alert", hidden: true }, N.abandon);
    var cote = champ.closest("label") || champ;
    cote.parentNode.insertBefore(barre, cote.nextSibling);
    barre.parentNode.insertBefore(statut, barre.nextSibling);
    statut.parentNode.insertBefore(pastilles, statut.nextSibling);
    pastilles.parentNode.insertBefore(racine, pastilles.nextSibling);
    racine.parentNode.insertBefore(abandon, racine.nextSibling);
    var objets = R.el("input", { type: "hidden", name: "objets" }), brouillon = form.elements.brouillon || R.el("input", { type: "hidden", name: "brouillon" });
    form.appendChild(objets); if (!brouillon.parentNode) { form.appendChild(brouillon); }
    ta.setAttribute("aria-haspopup", "listbox"); ta.setAttribute("aria-controls", "note-liste-corps"); ta.setAttribute("aria-expanded", "false"); ta.setAttribute("aria-autocomplete", "list");

    var S = { etat: M.creer(), histo: M.historique(), liste: null, dernier: { genre: "", t: 0 }, curseur: 0, ignore: -1, abandon: false };
    var liste = LISTE.creer(racine, { choisir: function (l) { choisir(l); }, change: function () {
      ta.setAttribute("aria-expanded", S.liste ? "true" : "false");
      if (S.liste && liste.activeId()) { ta.setAttribute("aria-activedescendant", liste.activeId()); } else { ta.removeAttribute("aria-activedescendant"); }
    } });

    function dessiner() {
      var e = S.etat, pos = 0;
      mir.replaceChildren();
      e.passages.slice().sort(function (a, b) { return a.debut - b.debut; }).forEach(function (p) {
        if (p.debut > pos) { mir.appendChild(d.createTextNode(e.texte.slice(pos, p.debut))); }
        var premier = e.objets[p.cles[0]];
        mir.appendChild(R.el("mark", { "class": "note-passage", "data-genre": premier ? premier.genre : "" }, e.texte.slice(p.debut, p.fin)));
        pos = p.fin;
      });
      mir.appendChild(d.createTextNode(e.texte.slice(pos) + "\n"));
      pastilles.replaceChildren();
      e.passages.forEach(function (p) {
        p.cles.forEach(function (cle) {
          var o = e.objets[cle], dit = N.pastille(o, NAT[o.nature]);
          pastilles.appendChild(R.el("li", { "class": "note-pastille", "data-genre": o.genre },
            R.el("span", null, dit),
            R.el("button", { type: "button", "class": "note-retirer", "aria-label": N.retirer(dit), onclick: function () { retirerObjet(cle); } }, "×")));
        });
      });
      mir.scrollTop = ta.scrollTop;
    }

    function memoriser(genre, coupe) {
      var t = Date.now();
      if (genre === "frappe" && !coupe && S.dernier.genre === "frappe" && t - S.dernier.t < 1000) { S.dernier.t = t; return; }
      M.memoriser(S.histo, { etat: M.copie(S.etat), curseur: S.curseur });
      S.dernier = { genre: genre, t: t };
    }
    function poser(etat, curseur) {
      S.etat = etat; ta.value = etat.texte; ta.setSelectionRange(curseur, curseur); S.curseur = curseur; S.abandon = false; abandon.hidden = true;
      dessiner(); rafraichirListe();
    }
    function dire(texte) { statut.textContent = texte || ""; }
    function ecrireTexte(debut, fin, texte) {
      memoriser("choix");
      poser(M.editer(S.etat, S.etat.texte.slice(0, debut) + texte + S.etat.texte.slice(fin)), debut + texte.length);
    }
    function ecrire(debut, fin, texte, lesObjets, garde) {
      memoriser("choix");
      var r = M.inserer(S.etat, debut, fin, texte, lesObjets, garde);
      poser(r.etat, r.curseur);
    }
    function retirerObjet(cle) { memoriser("retrait"); var r = M.retirerObjet(S.etat, cle); poser(r.etat, Math.min(r.curseur, r.etat.texte.length)); ta.focus(); }

    function metaDe(vue, ancre) {
      var m = {};
      if (vue === D.vues.commandes) { m.commandes = CMD; }
      if (vue === D.vues.entreprise) { m.titre = N.entreprises; m.aLaMain = true; }
      if (vue === D.vues.demande) { m.requete = function (t) { return M.lireNombre(t).reste; }; m.phrase = N.pasDeNombre; }
      return m;
    }
    function ouvrirListe(signe, debut, tape, par, vue, ancre) {
      vue = vue || D.signes[signe];
      S.liste = { signe: signe, vue: vue, debut: debut, tape: tape, ouvertPar: par, ancre: !!ancre, reste: !!ancre && vue === D.vues.demande };
      liste.ouvrir(vue, signe, tape, metaDe(vue, ancre));
    }
    function rafraichirListe() {
      var t = ta.value, c = ta.selectionStart, ls = S.liste;
      if (ls && ls.ancre) {
        var bout = t.slice(ls.debut, c);
        if (c < ls.debut || /\n/.test(bout)) { fermerListe(false); return; }
        ls.tape = bout; liste.taper(bout); return;
      }
      var sg = M.signeEnCours(t, c);
      if (!sg || !D.signes[sg.signe]) { if (ls) { fermerListe(false); } S.ignore = -1; return; }
      if (ls && ls.debut === sg.debut && ls.signe === sg.signe) { ls.tape = sg.tape; liste.taper(sg.tape); return; }
      if (S.ignore === sg.debut) { return; }
      ouvrirListe(sg.signe, sg.debut, sg.tape, "tape");
    }

    function fermerListe(effacer) {
      var ls = S.liste;
      if (!ls) { return; }
      S.liste = null; liste.fermer();
      if (effacer && !ls.ancre && (ls.signe === "/" || !ls.tape)) { ecrireTexte(ls.debut, Math.max(ls.debut, ta.selectionStart), ""); } else if (!ls.ancre) { S.ignore = ls.debut; }
    }

    function choisir(l) {
      var ls = S.liste;
      if (!ls || !l) { return; }
      var debut = ls.debut, fin = ta.selectionStart, vue = ls.vue;
      if (vue === D.vues.commandes) { lancer(liste.cleDe(l.res), debut, fin); return; }
      S.liste = null; liste.fermer();
      if (vue === D.vues.intervention) { intervention(liste.cleDe(l.res), debut, fin); }
      else if (vue === D.vues.entreprise) {
        var texte = l.main || l.res.libelle;
        ecrire(debut, fin, texte, [l.main ? { genre: "interlocuteur", libelle: texte } : { genre: "interlocuteur", interlocuteur: liste.cleDe(l.res), libelle: texte }], false);
      } else if (vue === D.vues.demande) { demande(liste.cleDe(l.res), ls, debut, fin); }
      else if (vue === D.vues.mention || vue === D.vues.boucle || vue === D.vues.lieu || vue === D.vues.affectation) {
        var mot = (D.liens[ls.signe] || {})[l.res.type];
        if (!mot) { return; }
        ecrire(debut, fin, l.res.libelle, [{ genre: l.res.type, cible: liste.cleDe(l.res), libelle: l.res.libelle, signe: ls.signe, mot: mot }], false);
      }
      else if (vue === D.vues.document) { ecrire(debut, fin, l.res.libelle, [{ genre: l.res.type === "ticket" ? "ticket" : "document", cible: liste.cleDe(l.res), libelle: l.res.libelle }], false); }
    }
    function intervention(code, debut, fin) {
      var inv = D.interventions.filter(function (i) { return i.code === code; })[0];
      if (!inv) { return; }
      if (inv.effet === "pieces_attendues") {
        ecrire(debut, fin, inv.passage, D.pieces_urgentes.map(function (nature) { return { genre: "demande", nature: nature, nombre: 1, au_syndic: false }; }), true);
      } else if (inv.effet === "entreprise") {
        ecrireTexte(debut, fin, inv.passage + " ");
        ouvrirListe("", S.curseur, "", "commande", D.vues.entreprise, true);
      } else { ecrireTexte(debut, fin, inv.passage); }
    }
    function demande(code, ls, debut, fin) {
      var nature = NAT[code], nombre = M.lireNombre(ls.tape).nombre;
      if (!nature) { return; }
      var dit = nombre === 1 ? nature.un : nombre + " " + nature.plusieurs;
      ecrire(debut, fin, dit + " à demander au syndic", [{ genre: "demande", nature: code, nombre: nombre, au_syndic: true }], false);
      ouvrirListe("", S.curseur, "", "commande", D.vues.demande, true);
    }
    function insererSigne(signe, par) {
      var t = ta.value, c = ta.selectionStart, avant = c > 0 && !/\s/.test(t.charAt(c - 1)) ? " " : "";
      S.ignore = c + avant.length;
      ecrireTexte(c, c, avant + signe);
      S.ignore = -1;
      ouvrirListe(signe, S.curseur - 1, "", par);
    }
    function faireTache() {
      var r = M.faireTache(ta.value, ta.selectionStart);
      memoriser("tache"); poser(M.editer(S.etat, r.texte), r.curseur);
    }

    function lancer(id, debut, fin) {
      var info = CMD[id] || {};
      S.liste = null; liste.fermer();
      ecrireTexte(debut, fin, "");
      if (D.signes[info.touche]) { insererSigne(info.touche, "commande"); return; }
      if (info.a_venir) { dire(N.aVenir(info.nom)); return; }
      if (!info.agit_ici) { dire(N.pasIci(info.nom, info.ailleurs && info.ailleurs.length ? info.ailleurs[0].nom : "ailleurs")); return; }
      if (D.commandes_qui_ecrivent[id]) { ecrireTexte(S.curseur, S.curseur, D.commandes_qui_ecrivent[id]); return; }
      if (id === ID.tache) { faireTache(); return; }
      if (id === ID.enregistrer) { enregistrer(); return; }
      if (id === ID.barre) { if (w.CSRechercheBarre) { w.CSRechercheBarre.ouvrir(); } return; }
      dire(N.auClavier(info.nom, info.touche));
    }
    function enregistrer() {
      fermerListe(true);
      if (form.requestSubmit) { form.requestSubmit(); } else { form.submit(); }
    }

    function aller(instantane) {
      if (!instantane) { return; }
      S.liste = null; liste.fermer(); S.ignore = -1;
      poser(instantane.etat, Math.min(instantane.curseur, instantane.etat.texte.length));
    }
    function defaire() { aller(M.defaire(S.histo, { etat: M.copie(S.etat), curseur: S.curseur })); }
    function refaire() { aller(M.refaire(S.histo, { etat: M.copie(S.etat), curseur: S.curseur })); }

    function surTouche(ev) {
      var k = ev.key, ctrl = ev.ctrlKey || ev.metaKey, bas = typeof k === "string" ? k.toLowerCase() : "";
      if (ctrl && bas === "k") { fermerListe(false); return; }
      if (ctrl && bas === "l") { ev.preventDefault(); fermerListe(false); faireTache(); return; }
      if (ctrl && bas === "z") { ev.preventDefault(); if (ev.shiftKey) { refaire(); } else { defaire(); } return; }
      if (ctrl && bas === "y") { ev.preventDefault(); refaire(); return; }
      if (ctrl && k === "Enter") { ev.preventDefault(); enregistrer(); return; }
      if (S.liste) { surToucheDeListe(ev); return; }
      if (k === "Enter" && !ev.shiftKey) {
        var r = M.entreeDansTache(ta.value, ta.selectionStart);
        if (r) { ev.preventDefault(); memoriser("tache"); poser(M.editer(S.etat, r.texte), r.curseur); }
        return;
      }
      if (k === "Tab") {
        var t = M.retrait(ta.value, ta.selectionStart, ev.shiftKey);
        if (t) { ev.preventDefault(); memoriser("tache"); poser(M.editer(S.etat, t.texte), t.curseur); }
        return;
      }
      if (k === "Escape" && ta.value.trim() && !S.abandon) { ev.preventDefault(); ev.stopPropagation(); S.abandon = true; abandon.hidden = false; }
    }
    function surToucheDeListe(ev) {
      var k = ev.key, ls = S.liste;
      if (k === "ArrowDown" || k === "ArrowUp") { ev.preventDefault(); liste.bouger(k === "ArrowDown" ? 1 : -1); return; }
      if (k === "Tab") { ev.preventDefault(); return; }
      if (k === "Escape") { ev.preventDefault(); ev.stopPropagation(); fermerListe(true); return; }
      if (k !== "Enter") { return; }
      ev.preventDefault();
      var l = liste.courante();

      if (!l || (ls.ouvertPar === "tape" && !ls.tape) || (ls.reste && !ls.tape)) { fermerListe(false); return; }
      choisir(l);
    }
    ta.addEventListener("keydown", surTouche);
    ta.addEventListener("input", function () {
      memoriser("frappe", ta.value.length > S.etat.texte.length && !!D.signes[ta.value.charAt(ta.selectionStart - 1)]); S.etat = M.editer(S.etat, ta.value); S.abandon = false; abandon.hidden = true; dire("");
      dessiner(); rafraichirListe(); S.curseur = ta.selectionStart;
    });
    ta.addEventListener("scroll", function () { mir.scrollTop = ta.scrollTop; });
    ta.addEventListener("blur", function () { fermerListe(false); });
    ta.addEventListener("click", function () { S.curseur = ta.selectionStart; rafraichirListe(); });

    D.commandes.forEach(function (c) {
      if (!c.agit_ici || !(D.signes[c.touche] || c.id === ID.tache)) { return; }
      barre.appendChild(R.el("button", { type: "button", "class": "note-signe", "data-commande": c.id, title: c.nom + " : " + c.sens, "aria-label": c.nom,
        onmousedown: function (ev) { ev.preventDefault(); },
        onclick: function () { ta.focus(); if (c.id === ID.tache) { faireTache(); } else { insererSigne(c.touche, "bouton"); } } }, R.kbd(c.touche === "Ctrl+L" ? "☐" : c.touche)));
    });
    form.addEventListener("submit", function () {
      fermerListe(true);
      var envoi = M.envoi(S.etat), tous = envoi.objets;
      brouillon.value = JSON.stringify(S.etat);
      objets.value = tous.taches.length || tous.demandes.length || tous.entreprises.length || tous.mentions.length ? JSON.stringify(tous) : "";
      ta.value = envoi.texte;

      w.setTimeout(function () { ta.value = S.etat.texte; }, 0);
    });

    var depart = M.creer();
    try {
      var b = brouillon.value ? JSON.parse(brouillon.value) : null;
      if (b && typeof b.texte === "string" && Array.isArray(b.passages) && b.objets && typeof b.objets === "object") { depart = b; }
    } catch (erreur) { depart = M.creer(); }
    if (depart.texte) { ta.value = depart.texte; } else { depart.texte = ta.value; }
    S.etat = depart;
    dessiner();
    w.CSNote = { etat: S, liste: liste, texte: function () { return ta.value; } };
  }
  if (d.readyState === "complete") { amorcer(); } else { d.addEventListener("DOMContentLoaded", amorcer); }
}(window, document));
