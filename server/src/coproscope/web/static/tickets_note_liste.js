(function (w, d) {
  "use strict";
  var ETATS_LUS = { lue: true, vide: true };

  function creer(racine, rappels) {
    var API = w.CSRechercheApi, P = w.CSRecherchePhrases, R = w.CSRechercheRendu, N = w.CSNotePhrases;
    var corps = R.el("div", { "class": "note-liste-corps", role: "listbox", id: "note-liste-corps", "aria-label": N.liste });
    var volet = R.el("div", { "class": "cs-rech-volet note-volet", "aria-live": "polite" });
    var pied = R.el("div", { "class": "cs-rech-pied note-liste-pied" }, R.touches(N.touches));
    racine.replaceChildren(R.el("div", { "class": "note-liste-colonnes" }, corps, volet), pied);
    var S = { ouverte: false, vue: "", signe: "", tape: "", meta: {}, rep: null, lignes: [], sel: 0, seq: 0, panne: "" };
    var L = { etat: S };

    function somme(rep) { return rep.groupes.reduce(function (n, g) { return n + g.total; }, 0); }

    function titresLus(rep) {
      var titres = {};
      rep.groupes.forEach(function (g) { titres[g.type] = g.titre; });
      return rep.sources.filter(function (s) { return ETATS_LUS[s.etat] && titres[s.type]; }).map(function (s) { return titres[s.type]; });
    }

    L.cleDe = function (res) { var p = res.type + ":"; return res.id.slice(0, p.length) === p ? res.id.slice(p.length) : res.id; };
    function requete() { return S.meta.requete ? S.meta.requete(S.tape) : S.tape; }

    L.ouvrir = function (vue, signe, tape, meta) {
      S.ouverte = true; S.vue = vue; S.signe = signe; S.tape = tape || ""; S.meta = meta || {}; S.rep = null; S.lignes = []; S.sel = 0; S.panne = "";
      racine.hidden = false;
      L.interroger();
    };
    L.fermer = function () { S.ouverte = false; S.seq++; S.rep = null; S.lignes = []; racine.hidden = true; if (rappels.change) { rappels.change(); } };
    L.taper = function (tape) { if (S.ouverte && tape !== S.tape) { S.tape = tape; S.sel = 0; L.interroger(); } };
    L.interroger = function () {
      var n = ++S.seq;
      if (!API || !API.pret()) { S.panne = P.erreurReseau; L.rendre(); return; }
      API.poster({ vue: S.vue, q: requete(), frappe: true }).then(function (r) {
        if (n !== S.seq || !S.ouverte) { return; }
        if (!r.ok || !r.donnees) { S.rep = null; S.panne = r.statut === 0 ? P.erreurReseau : P.refus(r.donnees); } else { S.rep = r.donnees; S.panne = ""; }
        S.sel = 0;
        L.rendre();
      });
      L.rendre();
    };

    function fabriquerLignes() {
      var lignes = [];
      if (S.rep) {
        S.rep.groupes.forEach(function (g) {
          g.resultats.forEach(function (res) { lignes.push({ cle: "n:" + res.type + ":" + res.id, res: res, titre: g.titre }); });
        });
      }
      if (S.meta.aLaMain && S.tape.trim()) { lignes.push({ cle: "n:main", main: S.tape.trim() }); }
      S.lignes = lignes;
    }
    function ligneEnMain(l) {
      return R.el("div", { "class": "cs-rech-ligne note-ligne-main", role: "option", id: "cs-rech-o-" + l.cle, "data-cle": l.cle, "aria-selected": l === S.lignes[S.sel] ? "true" : "false",
        onmousedown: function (ev) { ev.preventDefault(); }, onmousemove: function () { L.survol(l.cle); }, onclick: function () { L.survol(l.cle); rappels.choisir(l); } },
        R.el("span", { "class": "cs-rech-nom" }, N.aLaMain(l.main)));
    }
    function ligneDeCommande(l, info) {
      var grise = info && !info.agit_ici;

      var detail = info && info.a_venir && info.court ? N.aVenirCourt(info.court) : (l.res.detail || "");
      return R.el("div", { "class": "cs-rech-ligne note-ligne-commande" + (grise ? " is-grisee" : ""), role: "option", id: "cs-rech-o-" + l.cle, "data-cle": l.cle,
        "data-commande": L.cleDe(l.res), "aria-selected": l === S.lignes[S.sel] ? "true" : "false", "aria-disabled": grise ? "true" : null,
        onmousedown: function (ev) { ev.preventDefault(); }, onmousemove: function () { L.survol(l.cle); }, onclick: function () { L.survol(l.cle); rappels.choisir(l); } },
        R.kbd(info ? info.touche : ""), R.el("span", { "class": "cs-rech-nom" }, l.res.libelle), R.el("span", { "class": "cs-rech-ctx" }, detail));
    }
    function vide() {
      var rep = S.rep;
      if (S.panne) { return S.panne; }
      if (!rep) { return ""; }

      if (rep.sous_le_seuil) { return P.casVide("sous_le_seuil"); }
      if (rep.non_lus.length && !rep.groupes.length) { return P.nonLu(rep.non_lus.map(function (x) { return x.titre; })); }
      var mots = S.tape.trim().split(/\s+/).filter(Boolean);
      if (rep.cas_vide === "rien_trouve" && mots.length === 1) { return P.motSansReponse([mots[0]], titresLus(rep)); }
      return P.casVide(rep.cas_vide || "rien_trouve");
    }
    L.rendre = function () {
      if (!S.ouverte) { return; }
      fabriquerLignes();
      corps.replaceChildren();
      if (S.meta.titre) { corps.appendChild(R.groupe(S.meta.titre, null)); }
      if (S.meta.phrase) { corps.appendChild(R.indice(S.meta.phrase)); }
      var rep = S.rep, indice = vide();
      if (rep && rep.plus_lente) { corps.appendChild(R.indice(P.plusLente)); }
      if (rep) {
        rep.groupes.forEach(function (g) {
          if (!g.resultats.length) { return; }
          corps.appendChild(R.groupe(g.titre, (g.au_moins ? "au moins " : "") + g.total));
          g.resultats.forEach(function (res) {
            var l = S.lignes.filter(function (x) { return x.res === res; })[0];
            if (S.meta.commandes) { corps.appendChild(ligneDeCommande(l, S.meta.commandes[L.cleDe(res)])); return; }
            corps.appendChild(R.ligne(res, l.cle, { sel: l === S.lignes[S.sel] }, { survol: L.survol, ouvrir: function () { L.survol(l.cle); rappels.choisir(l); }, choisir: function () {} }));
          });
          if (g.total > g.resultats.length) { corps.appendChild(R.indice(P.resteNonMontre(g.total - g.resultats.length, g.titre, g.au_moins), { "class": "cs-rech-indice cs-rech-autres" })); }
        });
      }
      if (!S.lignes.filter(function (l) { return !l.main; }).length && indice) { corps.appendChild(R.indice(indice)); }

      if (rep && rep.non_lus.length && rep.groupes.length) { corps.appendChild(R.indice(P.nonLuEnPlus(rep.non_lus.map(function (x) { return x.titre; })))); }
      S.lignes.forEach(function (l) { if (l.main) { corps.appendChild(ligneEnMain(l)); } });
      rendreVolet();
      if (rappels.change) { rappels.change(); }
    };
    function rendreVolet() {
      var l = S.lignes[S.sel];
      volet.replaceChildren();
      if (!l) { return; }
      if (l.main) { volet.appendChild(R.el("h3", null, N.aLaMain(l.main))); volet.appendChild(R.el("p", { "class": "cs-rech-volet-val" }, N.aLaMainDetail)); return; }
      volet.appendChild(R.el("h3", null, l.res.libelle));
      volet.appendChild(R.el("p", null, R.repere(l.res.type), l.titre));
      if (l.res.detail) { volet.appendChild(R.el("p", { "class": "cs-rech-volet-val" }, l.res.detail)); }
      if (l.res.raisons && l.res.raisons.length) {
        volet.appendChild(R.el("ul", { "class": "cs-rech-volet-raisons" }, l.res.raisons.map(function (r) { return R.el("li", null, P.trouveDans(r.champ, r.mode)); })));
      }
      if (l.res.approchant) { volet.appendChild(R.el("p", null, "Réponse proche, pas exacte.")); }
    }
    function surligner() {
      Array.prototype.forEach.call(corps.querySelectorAll("[data-cle]"), function (n) { n.setAttribute("aria-selected", n.getAttribute("data-cle") === (S.lignes[S.sel] || {}).cle ? "true" : "false"); });
      rendreVolet();
      var c = corps.querySelector("[aria-selected=true]");
      if (c && c.scrollIntoView) { c.scrollIntoView({ block: "nearest" }); }
      if (rappels.change) { rappels.change(); }
    }
    L.survol = function (cle) {
      var i = -1;
      S.lignes.forEach(function (l, n) { if (l.cle === cle) { i = n; } });
      if (i >= 0 && i !== S.sel) { S.sel = i; surligner(); }
    };
    L.bouger = function (pas) { if (S.lignes.length) { S.sel = Math.max(0, Math.min(S.lignes.length - 1, S.sel + pas)); surligner(); } };
    L.courante = function () { return S.ouverte ? S.lignes[S.sel] || null : null; };
    L.activeId = function () { var l = L.courante(); return l ? "cs-rech-o-" + l.cle : ""; };
    return L;
  }
  w.CSNoteListe = { creer: creer };
}(window, document));
