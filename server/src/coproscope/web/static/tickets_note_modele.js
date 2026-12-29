(function (w) {
  "use strict";
  var CASE = "☐ ", PAS = "  ", PROFONDEUR_MAX = 3;
  var LIGNE_TACHE = /^( *)☐ (.*)$/;
  var PREFIXE = { demande: "d", interlocuteur: "e", document: "m", ticket: "m", etape: "t" };

  function creer() { return { texte: "", passages: [], objets: {} }; }
  function copie(e) { return JSON.parse(JSON.stringify(e)); }

  function difference(a, b) {
    var p = 0, s = 0, max = Math.min(a.length, b.length);
    while (p < max && a.charAt(p) === b.charAt(p)) { p++; }
    while (s < max - p && a.charAt(a.length - 1 - s) === b.charAt(b.length - 1 - s)) { s++; }
    return { p: p, fin: a.length - s, insere: b.length - s - p, delta: b.length - a.length };
  }

  function editer(etat, nouveau) {
    var e = copie(etat), d = difference(etat.texte, nouveau);
    e.texte = nouveau;
    e.passages = [];
    etat.passages.forEach(function (p) {
      if (p.fin <= d.p) { e.passages.push(p); return; }
      if (p.debut >= d.fin) { e.passages.push({ debut: p.debut + d.delta, fin: p.fin + d.delta, cles: p.cles, garde: p.garde }); return; }
      p.cles.forEach(function (cle) { delete e.objets[cle]; });
    });
    return e;
  }

  function cleNeuve(etat, genre) {
    var prefixe = PREFIXE[genre] || "x", n = 1;
    while (etat.objets[prefixe + n]) { n++; }
    return prefixe + n;
  }

  function inserer(etat, debut, fin, texte, objets, garde) {
    var e = copie(etat), delta = texte.length - (fin - debut), cles = [];
    e.texte = etat.texte.slice(0, debut) + texte + etat.texte.slice(fin);
    e.passages = etat.passages.map(function (p) { return p.debut >= fin ? { debut: p.debut + delta, fin: p.fin + delta, cles: p.cles, garde: p.garde } : p; });
    objets.forEach(function (objet) { var cle = cleNeuve(e, objet.genre); e.objets[cle] = objet; cles.push(cle); });
    e.passages.push({ debut: debut, fin: debut + texte.length, cles: cles, garde: !!garde });
    e.passages.sort(function (a, b) { return a.debut - b.debut; });
    return { etat: e, curseur: debut + texte.length };
  }

  function retirer(etat, indice) {
    var p = etat.passages[indice], e = copie(etat), taille = p.fin - p.debut;
    e.texte = etat.texte.slice(0, p.debut) + etat.texte.slice(p.fin);
    e.passages = [];
    etat.passages.forEach(function (q, i) {
      if (i === indice) { q.cles.forEach(function (cle) { delete e.objets[cle]; }); return; }
      e.passages.push(q.debut >= p.fin ? { debut: q.debut - taille, fin: q.fin - taille, cles: q.cles, garde: q.garde } : q);
    });
    return { etat: e, curseur: p.debut };
  }

  function retirerObjet(etat, cle) {
    var i = -1;
    etat.passages.forEach(function (p, n) { if (p.cles.some(function (c) { return c === cle; })) { i = n; } });
    if (i < 0) { return { etat: copie(etat), curseur: etat.texte.length }; }
    var p = etat.passages[i];
    if (p.cles.length === 1 && !p.garde) { return retirer(etat, i); }
    var e = copie(etat);
    delete e.objets[cle];
    e.passages[i].cles = p.cles.filter(function (c) { return c !== cle; });
    if (!e.passages[i].cles.length) { e.passages.splice(i, 1); }
    return { etat: e, curseur: p.fin };
  }

  function signeEnCours(texte, curseur) {
    var m = /(^|\s)([@+^!€&%\/])([^\s@+^!€&%\/]*)$/.exec(texte.slice(0, curseur));
    return m ? { signe: m[2], debut: m.index + m[1].length, tape: m[3] } : null;
  }

  function lireNombre(tape) {
    var m = /^(\d{1,2})(.*)$/.exec(tape);
    return m ? { nombre: Math.min(99, Math.max(1, parseInt(m[1], 10))), reste: m[2], chiffres: true } : { nombre: 1, reste: tape, chiffres: false };
  }

  function ligneDe(texte, curseur) {
    var debut = texte.lastIndexOf("\n", curseur - 1) + 1, apres = texte.slice(curseur).search(/\n/);
    return { debut: debut, fin: apres < 0 ? texte.length : curseur + apres };
  }
  function niveauDe(indent) { return Math.floor(indent.length / PAS.length); }

  function faireTache(texte, curseur) {
    var l = ligneDe(texte, curseur), ligne = texte.slice(l.debut, l.fin), m = /^( *)(.*)$/.exec(ligne);
    if (LIGNE_TACHE.test(ligne)) { return { texte: texte, curseur: curseur }; }
    return { texte: texte.slice(0, l.debut) + m[1] + CASE + m[2] + texte.slice(l.fin), curseur: curseur + CASE.length };
  }

  function entreeDansTache(texte, curseur) {
    var l = ligneDe(texte, curseur), ligne = texte.slice(l.debut, l.fin), m = LIGNE_TACHE.exec(ligne);
    if (!m) { return null; }
    if (!m[2].trim()) { return { texte: texte.slice(0, l.debut) + texte.slice(l.fin), curseur: l.debut }; }
    var avant = texte.slice(0, curseur), reste = texte.slice(curseur), debut = "\n" + m[1] + CASE;
    return { texte: avant + debut + reste, curseur: curseur + debut.length };
  }

  function retrait(texte, curseur, remonter) {
    var l = ligneDe(texte, curseur), ligne = texte.slice(l.debut, l.fin), m = LIGNE_TACHE.exec(ligne);
    if (!m) { return null; }
    var niveau = niveauDe(m[1]);
    if (remonter) {
      if (!niveau) { return { texte: texte, curseur: curseur }; }
      return { texte: texte.slice(0, l.debut) + ligne.slice(PAS.length) + texte.slice(l.fin), curseur: Math.max(l.debut, curseur - PAS.length) };
    }
    var avant = l.debut > 0 ? ligneDe(texte, l.debut - 1) : null, precedent = avant ? LIGNE_TACHE.exec(texte.slice(avant.debut, avant.fin)) : null;
    if (!precedent || niveau > niveauDe(precedent[1]) || niveau >= PROFONDEUR_MAX) { return { texte: texte, curseur: curseur }; }
    return { texte: texte.slice(0, l.debut) + PAS + ligne + texte.slice(l.fin), curseur: curseur + PAS.length };
  }

  function repere(genre, cle) { return "[[" + genre + ":" + cle + "]]"; }

  function envoi(etat) {
    var sortie = { taches: [], demandes: [], entreprises: [], mentions: [] }, lignes = [], pile = [], numero = 0, debut = 0;
    var passages = etat.passages.slice().sort(function (a, b) { return a.debut - b.debut; });
    etat.texte.split("\n").forEach(function (ligne) {
      var fin = debut + ligne.length;
      var dedans = passages.filter(function (p) { return p.debut >= debut && p.fin <= fin; });
      var m = LIGNE_TACHE.exec(ligne);
      if (m && !m[2].trim()) { lignes.push(""); debut = fin + 1; return; }
      if (m) {
        numero++;
        var cle = "t" + numero, niveau = niveauDe(m[1]), parent = "";
        for (var n = niveau - 1; n >= 0 && !parent; n--) { parent = pile[n] || ""; }
        pile.length = niveau; pile[niveau] = cle;
        sortie.taches.push({ cle: cle, libelle: m[2].trim(), sous_tache_de: parent });
        lignes.push(m[1] + repere("etape", cle) + dedans.map(function (p) { return " " + p.cles.map(function (c) { return repereDeObjet(etat.objets[c], c); }).join(" "); }).join(""));
      } else {
        var sortieLigne = "", curseur = debut;
        dedans.forEach(function (p) {
          sortieLigne += etat.texte.slice(curseur, p.debut);
          sortieLigne += p.garde ? etat.texte.slice(p.debut, p.fin) + p.cles.map(function (c) { return " " + repereDeObjet(etat.objets[c], c); }).join("")
            : p.cles.map(function (c) { return repereDeObjet(etat.objets[c], c); }).join(" ");
          curseur = p.fin;
        });
        lignes.push(sortieLigne + etat.texte.slice(curseur, fin));
      }
      debut = fin + 1;
    });
    Object.keys(etat.objets).forEach(function (cle) {
      var o = etat.objets[cle];
      if (o.genre === "demande") { sortie.demandes.push({ cle: cle, nature: o.nature, nombre: o.nombre, au_syndic: o.au_syndic !== false }); }
      else if (o.genre === "interlocuteur") {

        if (!o.interlocuteur) { sortie.entreprises.push({ cle: cle, libelle: o.libelle }); }
        else if (!sortie.entreprises.some(function (x) { return x.interlocuteur === o.interlocuteur; })) { sortie.entreprises.push({ interlocuteur: o.interlocuteur }); }
      }
      else if (o.signe) { sortie.mentions.push({ genre: o.genre, cible: o.cible, signe: o.signe }); }
      else if (o.genre === "document" || o.genre === "ticket") { sortie.mentions.push({ genre: o.genre, cible: o.cible }); }
    });
    return { texte: lignes.join("\n"), objets: sortie };
  }

  function repereDeObjet(objet, cle) { return repere(objet.genre, objet.cible || objet.interlocuteur || cle); }

  function historique() { return { avant: [], apres: [] }; }
  function memoriser(h, instantane) { h.avant.push(instantane); if (h.avant.length > 200) { h.avant.shift(); } h.apres.length = 0; }
  function defaire(h, courant) { if (!h.avant.length) { return null; } h.apres.push(courant); return h.avant.pop(); }
  function refaire(h, courant) { if (!h.apres.length) { return null; } h.avant.push(courant); return h.apres.pop(); }

  w.CSNoteModele = { creer: creer, copie: copie, difference: difference, editer: editer, inserer: inserer, retirer: retirer, retirerObjet: retirerObjet,
    signeEnCours: signeEnCours, lireNombre: lireNombre, faireTache: faireTache, entreeDansTache: entreeDansTache, retrait: retrait,
    envoi: envoi, historique: historique, memoriser: memoriser, defaire: defaire, refaire: refaire, CASE: CASE };
}(typeof window !== "undefined" ? window : globalThis));
