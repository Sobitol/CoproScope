(function (racine) {
  "use strict";

  var LIBELLES = { civilite: "civilité", prenoms: "prénoms", nom: "nom", nom_naissance: "nom de naissance", forme: "forme",
    denomination: "dénomination", siren: "SIREN", courriel: "courriel", telephone: "téléphone", adresse: "adresse" };

  var CIVILITES = { "m": "Monsieur", "mr": "Monsieur", "monsieur": "Monsieur", "mme": "Madame", "madame": "Madame",
    "mlle": "Madame", "mademoiselle": "Madame" };

  var MORALES = ["societe", "association", "syndicat", "fondation", "cabinet", "etude", "groupe", "mutuelle", "office", "agence"];

  var NAISSANCE = ["ne", "nee"], USAGE = ["epouse", "ep", "epoux", "veuve", "vve"];

  function plat(s) { return String(s || "").toLowerCase().normalize("NFD").replace(/\p{M}+/gu, "").replace(/\.$/, ""); }
  function espaces(s) { return String(s || "").replace(/[  \t]/g, " ").replace(/ {2,}/g, " ").trim(); }

  function majuscules(mot) { return /\p{Lu}.*\p{Lu}/u.test(mot) && !/\p{Ll}/u.test(mot); }

  function minuscules(mot) { return /^\p{Ll}/u.test(mot) && !/\p{Lu}/u.test(mot); }

  function connu(liste, mot) { return (liste || []).filter(function (x) { return plat(x) === plat(mot); })[0]; }

  var RE_COURRIEL = /[^\s@,;<>()"]+@[^\s@,;<>()"]+\.[a-z]{2,}/gi;
  var RE_TEL_FR = /(?:\+33|0033)[\s.\-]?[1-9](?:[\s.\-]?\d{2}){4}|\b0[1-9](?:[\s.\-]?\d{2}){4}\b/g;
  var RE_TEL_INTL = /\+\d{1,3}(?:[\s.\-]?\d){7,13}/g;
  var RE_SIRET = /\b(?:siret\s*:?\s*)?(\d{3})[\s.]?(\d{3})[\s.]?(\d{3})[\s.]?(\d{5})\b/gi;
  var RE_SIREN = /\b(?:siren|rcs[^\d,;]*)\s*:?\s*(\d{3})[\s.]?(\d{3})[\s.]?(\d{3})\b|\b(\d{3}) (\d{3}) (\d{3})\b/gi;
  var RE_CP = /\b\d{5}\b/;
  var RE_RUE = /^\d+\s*(?:bis|ter)?\b|\b(?:rue|avenue|av|boulevard|bd|chemin|impasse|allee|place|quai|route|cours|square|villa|residence|bat|batiment|app|appartement|lieu-dit|bp|cs)\b/;

  function telFrancais(t) {
    var d = t.replace(/\D/g, "");
    if (d.indexOf("0033") === 0) { d = "0" + d.slice(4); } else if (d.indexOf("33") === 0 && /^\+/.test(t)) { d = "0" + d.slice(2); }
    return d.length === 10 ? d.replace(/(\d{2})(?=\d)/g, "$1 ") : espaces(t);
  }

  function prendre(r, re, k, valeur) {
    var vues = [];
    r.reste = r.reste.replace(re, function () { vues.push(valeur.apply(null, arguments)); return " , "; });
    if (!vues.length) { return; }
    r.champs[k] = vues[0];
    vues.slice(1).forEach(function (v) { r.aRanger.push(v + " (" + LIBELLES[k] + " en plus)"); });
  }

  function decouper(mots) {
    if (!mots.length) { return { nom: "", prenoms: "", ordre: "" }; }
    var caps = mots.filter(majuscules);
    if (caps.length && caps.length < mots.length) {
      return { nom: caps.join(" "), prenoms: mots.filter(function (m) { return !majuscules(m); }).join(" "), ordre: "majuscules" };
    }
    if (mots.length === 1) { return { nom: mots[0], prenoms: "", ordre: "seul" }; }
    var casse = mots.some(function (m) { return !minuscules(m); });
    var particule = function (m) { return casse && minuscules(m); };
    var j = mots.length - 1;
    while (j > 1 && particule(mots[j - 1])) { j--; }
    var k = 0;
    while (k < mots.length - 1 && particule(mots[k])) { k++; }
    k++;
    return { nom: mots.slice(j).join(" "), prenoms: mots.slice(0, j).join(" "), ordre: "suppose",
             permute: { nom: mots.slice(0, k).join(" "), prenoms: mots.slice(k).join(" ") } };
  }

  function identite(r, seg, connus) {
    var mots = seg.split(" ").filter(Boolean), c = r.champs;
    var formeVue = mots.filter(function (m) { return connu(connus.formes, m); })[0];
    if (formeVue || MORALES.indexOf(plat(mots[0])) >= 0) {
      r.nature = "morale";
      c.forme = formeVue ? connu(connus.formes, formeVue) : "";
      c.denomination = seg;
      return;
    }
    if (/\s(?:et|&)\s/i.test(" " + seg + " ")) {
      r.nature = "physique";
      r.plusieurs = true;
      r.aRanger.push(seg + " (plusieurs personnes : une saisie par personne)");
      return;
    }
    r.nature = "physique";
    var classe = mots.length ? CIVILITES[plat(mots[0])] : "";
    var memes = (connus.civilites || []).filter(function (x) { return classe && CIVILITES[plat(x)] === classe; });
    var civilite = mots.length ? connu(connus.civilites, mots[0]) || memes[0] || classe : "";
    if (civilite) { c.civilite = civilite; mots.shift(); }
    var avant = mots, apres = [], lien = "";
    for (var i = 0; i < mots.length; i++) {
      var p = plat(mots[i]);
      if (NAISSANCE.indexOf(p) >= 0 || USAGE.indexOf(p) >= 0) {
        lien = NAISSANCE.indexOf(p) >= 0 ? "naissance" : "usage";
        avant = mots.slice(0, i);
        apres = mots.slice(i + 1);
        break;
      }
    }
    var d = decouper(avant);
    if (d.prenoms) { c.prenoms = d.prenoms; }
    if (d.nom) { c.nom = d.nom; }
    r.ordre = d.ordre;
    r.permute = d.permute || null;
    if (lien === "naissance") { c.nom_naissance = apres.join(" "); }
    if (lien === "usage" && apres.length) { c.nom_naissance = c.nom; c.nom = apres.join(" "); }
  }

  function reconnaitre(texte, connus) {
    connus = connus || {};
    var r = { nature: "", champs: {}, aRanger: [], ordre: "", plusieurs: false, permute: null, reste: " " + espaces(texte) + " " };
    prendre(r, RE_COURRIEL, "courriel", function (m) { return m; });
    prendre(r, RE_TEL_FR, "telephone", function (m) { return telFrancais(m); });
    if (!r.champs.telephone) { prendre(r, RE_TEL_INTL, "telephone", function (m) { return espaces(m); }); }
    prendre(r, RE_SIRET, "siren", function (m, a, b, c) { return a + b + c; });
    if (!r.champs.siren) { prendre(r, RE_SIREN, "siren", function (m, a, b, c, d, e, f) { return (a || d) + (b || e) + (c || f); }); }
    var segs = r.reste.split(/\s*[,;\n|]\s*/).map(espaces).filter(Boolean);
    var adresses = [], autres = [], libres = [];
    segs.forEach(function (s, i) {
      if (RE_CP.test(s)) {
        var debut = i;
        while (debut > 0 && libres[debut - 1] && RE_RUE.test(plat(segs[debut - 1]))) { debut--; libres[debut] = false; autres.pop(); }
        adresses.push(segs.slice(debut, i + 1).join(", "));
        libres[i] = false;
      } else { autres.push(s); libres[i] = true; }
    });
    if (adresses.length) { r.champs.adresse = adresses[0]; }
    adresses.slice(1).forEach(function (a) { r.aRanger.push(a + " (adresse en plus)"); });
    if (autres.length) { identite(r, autres.shift(), connus); }
    autres.forEach(function (s) { r.aRanger.push(s); });
    if (r.champs.siren && r.nature !== "morale" && r.nature !== "") {
      r.aRanger.push("SIREN " + r.champs.siren + " (une personne physique n'en a pas)");
      delete r.champs.siren;
    }
    delete r.reste;
    return r;
  }

  function cible(cle, nature) {
    if (cle === "adresse") { return nature === "morale" ? "siege" : ""; }
    return cle;
  }

  function etatPastille(reconnue, valeurChamp, champExiste) {
    if (!champExiste) { return "a_ranger"; }
    return valeurChamp === reconnue ? "appliquee" : "non_appliquee";
  }
  var ETATS = { appliquee: "appliquée", non_appliquee: "non appliquée : le champ garde ce qui y est écrit",
    a_ranger: "à ranger : aucun champ ne la reçoit" };

  function conditions(texte) {
    return String(texte || "").split(";").filter(Boolean).map(function (c) {
      var i = c.indexOf("=");
      return [c.slice(0, i), c.slice(i + 1).split("|")];
    });
  }

  function visible(liste, valeurs) {
    return liste.every(function (c) { return c[1].indexOf(valeurs[c[0]] === undefined ? "" : valeurs[c[0]]) !== -1; });
  }

  function valeurs(form) {
    var out = {};
    Array.prototype.forEach.call(form.elements, function (e) {
      if (!e.name) { return; }
      if (e.type === "radio" || e.type === "checkbox") {
        if (e.checked) { out[e.name] = e.value; } else if (!(e.name in out)) { out[e.name] = ""; }
      } else { out[e.name] = e.value; }
    });
    return out;
  }

  function appliquerConditions(form) {
    var v = valeurs(form);
    Array.prototype.forEach.call(form.querySelectorAll("[data-fcp-si]"), function (el) {
      el.hidden = !visible(conditions(el.getAttribute("data-fcp-si")), v);
    });
    Array.prototype.forEach.call(form.elements, function (e) {
      if (e.name && e.type !== "hidden") { e.disabled = !!e.closest("[data-fcp-si][hidden]"); }
    });
  }

  function champ(form, bloc, nom) {
    var e = form.elements.namedItem(bloc + "." + nom);
    return e && e.tagName ? e : null;
  }

  function pastille(doc, etat, texte) {
    var p = doc.createElement("span");
    p.className = "fcp-pastille";
    p.setAttribute("data-etat", etat);
    p.appendChild(doc.createTextNode(texte + " "));
    var s = doc.createElement("small");
    s.textContent = ETATS[etat];
    p.appendChild(s);
    return p;
  }

  function brancherBloc(doc, form, bloc, connus) {
    var nom = bloc.getAttribute("data-fcp-bloc"), natures = (bloc.getAttribute("data-fcp-natures") || "").split(" ");
    var zone = bloc.querySelector("[data-fcp-rapide]"), texte = bloc.querySelector("[data-fcp-rapide-texte]");
    var sortie = bloc.querySelector("[data-fcp-pastilles]");
    if (!zone || !texte || !sortie) { return; }
    zone.hidden = false;
    var etat = { permute: false, minuterie: null };
    var radiosNature = form.querySelectorAll('input[type="radio"][name="' + nom + '.nature"]');

    function lire() {
      var r = reconnaitre(texte.value, connus);
      if (etat.permute && r.permute) {
        var autre = { nom: r.champs.nom, prenoms: r.champs.prenoms };
        r.champs.nom = r.permute.nom;
        r.champs.prenoms = r.permute.prenoms;
        r.permute = autre;
      }
      var mode = form.querySelector('input[type="radio"][name="' + nom + '.mode"][value="nouvelle"]');
      if (mode && texte.value.trim()) { mode.checked = true; }
      var natureMain = Array.prototype.some.call(radiosNature, function (x) { return x.hasAttribute("data-fcp-main"); });
      if (r.nature && natures.indexOf(r.nature) !== -1 && !natureMain) {
        Array.prototype.forEach.call(radiosNature, function (x) { x.checked = x.value === r.nature; });
      }
      appliquerConditions(form);
      var nature = (form.querySelector('input[name="' + nom + '.nature"]:checked') || {}).value || natures[0];
      var vises = {};
      sortie.textContent = "";
      Object.keys(LIBELLES).forEach(function (cle) {
        var valeur = r.champs[cle];
        if (!valeur) { return; }
        var f = cible(cle, nature) ? champ(form, nom, cible(cle, nature)) : null;
        if (f && f.disabled) { f = null; }
        if (f) {
          vises[f.name] = true;
          if (!f.hasAttribute("data-fcp-main") && (f.value === "" || f.value === f.getAttribute("data-fcp-rempli"))) {
            f.value = valeur;
            f.setAttribute("data-fcp-rempli", valeur);
          }
        }
        var suppose = r.ordre === "suppose" && (cle === "nom" || cle === "prenoms") ? " (supposé)" : "";
        sortie.appendChild(pastille(doc, etatPastille(valeur, f ? f.value : "", !!f), LIBELLES[cle] + " : " + valeur + suppose));
      });
      r.aRanger.forEach(function (x) { sortie.appendChild(pastille(doc, "a_ranger", x)); });
      Array.prototype.forEach.call(bloc.querySelectorAll("[data-fcp-rempli]"), function (f) {
        if (!vises[f.name] && !f.hasAttribute("data-fcp-main") && f.value === f.getAttribute("data-fcp-rempli")) { f.value = ""; }
        if (!vises[f.name]) { f.removeAttribute("data-fcp-rempli"); }
      });
      if (r.permute) {
        var b = doc.createElement("button");
        b.type = "button";
        b.className = "fcp-bouton";
        b.textContent = "Permuter le nom et les prénoms";
        b.addEventListener("click", function () { etat.permute = !etat.permute; lire(); });
        sortie.appendChild(b);
      }
    }
    function plusTard() {
      clearTimeout(etat.minuterie);
      etat.minuterie = setTimeout(lire, 250);
    }
    texte.addEventListener("input", function () {
      if (!texte.value.trim()) { etat.permute = false; }
      plusTard();
    });
    bloc.addEventListener("input", function (ev) {
      if (ev.target === texte || !ev.target.name) { return; }
      ev.target.setAttribute("data-fcp-main", "");
      if (texte.value.trim()) { plusTard(); }
    });
  }

  function brancher(doc) {
    var form = doc.querySelector("form[data-fcp-geste]");
    if (!form) { return; }
    function liste(id) {
      var l = doc.getElementById(id);
      return l ? Array.prototype.map.call(l.options, function (o) { return o.value; }) : [];
    }
    var connus = { formes: liste("fcp-g-liste-forme"), civilites: liste("fcp-g-liste-civilite") };
    appliquerConditions(form);
    form.addEventListener("change", function () { appliquerConditions(form); });
    Array.prototype.forEach.call(form.querySelectorAll("[data-fcp-bloc]"), function (bloc) {
      brancherBloc(doc, form, bloc, connus);
    });
    var erreurs = doc.querySelector("[data-fcp-erreurs]");
    if (erreurs) { erreurs.focus(); }
  }

  if (typeof module === "object" && module.exports) {
    module.exports = { cles: Object.keys(LIBELLES), reconnaitre: reconnaitre, cible: cible, etatPastille: etatPastille,
                       conditions: conditions, visible: visible };
  } else if (racine && racine.document) {
    brancher(racine.document);
  }
})(this);
