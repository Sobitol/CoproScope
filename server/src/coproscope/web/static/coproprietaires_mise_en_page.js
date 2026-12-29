(function (racine) {
  "use strict";

  function garde(fenetre) {
    function magasin() { try { return fenetre.localStorage; } catch (e) { return null; } }
    return {
      lire: function (cle) { try { var m = magasin(); return m ? m.getItem("fcp-" + cle) : null; } catch (e) { return null; } },
      ecrire: function (cle, valeur) { try { var m = magasin(); if (m) { m.setItem("fcp-" + cle, valeur); } } catch (e) {   } }
    };
  }

  function etat(colonnes, voulu) {
    var connues = colonnes.map(function (c) { return c.code; });
    var ordre = (voulu && voulu.ordre || []).filter(function (c) { return connues.indexOf(c) !== -1; });
    connues.forEach(function (c) { if (ordre.indexOf(c) === -1) { ordre.push(c); } });
    var montrees = {};
    colonnes.forEach(function (c) {
      var choisie = voulu && voulu.montrees && voulu.montrees.hasOwnProperty(c.code) ? voulu.montrees[c.code] : null;
      montrees[c.code] = choisie === null ? c.parDefaut : !!choisie;
    });
    return { ordre: ordre, montrees: montrees };
  }

  function deplacer(ordre, code, sens) {
    var i = ordre.indexOf(code), j = i + sens;
    if (i === -1 || j < 0 || j >= ordre.length) { return ordre.slice(); }
    var out = ordre.slice(); out[i] = out[j]; out[j] = code;
    return out;
  }

  function colonnesDe(table) {
    return Array.prototype.map.call(table.querySelectorAll("thead th[data-col]"), function (th) {
      return { code: th.getAttribute("data-col"), libelle: th.textContent.replace(/[▲▽]/g, "").replace(/\s+/g, " ").trim(),
               parDefaut: !th.hasAttribute("hidden") };
    });
  }

  function appliquer(table, e) {
    Array.prototype.forEach.call(table.querySelectorAll("tr"), function (ligne) {
      var cellules = {};
      Array.prototype.forEach.call(ligne.children, function (c) {
        if (c.hasAttribute("data-col")) { cellules[c.getAttribute("data-col")] = c; }
      });
      var ancre = null;
      e.ordre.forEach(function (code) {
        var c = cellules[code];
        if (!c) { return; }
        c.hidden = !e.montrees[code];
        if (ancre === null) { ligne.insertBefore(c, ligne.firstElementChild); } else { ancre.after(c); }
        ancre = c;
      });
    });
  }

  function bouton(doc, texte, libelle, action) {
    var b = doc.createElement("button");
    b.type = "button"; b.textContent = texte; b.setAttribute("aria-label", libelle); b.addEventListener("click", action);
    return b;
  }

  function brancherColonnes(doc, magasin) {
    var table = doc.querySelector("[data-fcp-liste]"), bandeau = doc.querySelector(".fcp-bandeau");
    if (!table || !bandeau || !table.querySelector("thead th[data-col]")) { return; }
    var colonnes = colonnesDe(table), vue = doc.querySelector(".fcp-vue.est-active");
    var cle = "colonnes-" + (vue ? vue.textContent.replace(/[\d\s]+$/, "").trim() : "liste");
    var voulu = null;
    try { voulu = JSON.parse(magasin.lire(cle) || "null"); } catch (e) { voulu = null; }
    var courant = etat(colonnes, voulu);
    var zone = doc.createElement("div"), ouvrir = doc.createElement("button"), panneau = doc.createElement("div");
    zone.className = "fcp-colonnes";
    ouvrir.type = "button"; ouvrir.className = "fcp-bouton"; ouvrir.textContent = "Colonnes";
    ouvrir.setAttribute("aria-expanded", "false"); ouvrir.setAttribute("aria-controls", "fcp-colonnes-panneau");
    panneau.id = "fcp-colonnes-panneau"; panneau.className = "fcp-colonnes__panneau"; panneau.hidden = true;
    function garder() { magasin.ecrire(cle, JSON.stringify(courant)); }
    function dessiner() {
      appliquer(table, courant);
      panneau.textContent = "";
      var aide = doc.createElement("p");
      aide.textContent = "Cochez les colonnes à montrer ; les flèches les déplacent. Votre choix reste dans ce navigateur.";
      panneau.appendChild(aide);
      courant.ordre.forEach(function (code) {
        var c = colonnes.filter(function (x) { return x.code === code; })[0];
        var ligne = doc.createElement("div"), label = doc.createElement("label"), caseACocher = doc.createElement("input");
        ligne.className = "fcp-colonnes__ligne";
        caseACocher.type = "checkbox"; caseACocher.checked = courant.montrees[code];
        caseACocher.addEventListener("change", function () {
          courant.montrees[code] = caseACocher.checked; garder(); appliquer(table, courant);
        });
        label.appendChild(caseACocher); label.appendChild(doc.createTextNode(" " + c.libelle));
        ligne.appendChild(label);
        ligne.appendChild(bouton(doc, "←", "Déplacer « " + c.libelle + " » vers la gauche", function () {
          courant.ordre = deplacer(courant.ordre, code, -1); garder(); dessiner();
        }));
        ligne.appendChild(bouton(doc, "→", "Déplacer « " + c.libelle + " » vers la droite", function () {
          courant.ordre = deplacer(courant.ordre, code, 1); garder(); dessiner();
        }));
        panneau.appendChild(ligne);
      });
      panneau.appendChild(bouton(doc, "Remettre les colonnes d'origine", "Remettre les colonnes d'origine", function () {
        courant = etat(colonnes, null); garder(); dessiner();
      }));
    }
    ouvrir.addEventListener("click", function () {
      panneau.hidden = !panneau.hidden; ouvrir.setAttribute("aria-expanded", String(!panneau.hidden));
    });
    zone.appendChild(ouvrir); zone.appendChild(panneau); bandeau.appendChild(zone);
    dessiner();
  }

  function brancherModes(doc, magasin) {
    var modes = doc.querySelector("[data-fcp-modes]"), section = doc.querySelector(".fcp");
    if (!modes || !section) { return; }
    function poser(mode) {
      section.classList.toggle("fcp--tiroir", mode === "tiroir");
      Array.prototype.forEach.call(modes.querySelectorAll("button"), function (b) {
        b.setAttribute("aria-pressed", String(b.getAttribute("data-mode") === mode));
      });
    }
    poser(magasin.lire("mode") === "tiroir" ? "tiroir" : "volet");
    Array.prototype.forEach.call(modes.querySelectorAll("button"), function (b) {
      b.addEventListener("click", function () {
        magasin.ecrire("mode", b.getAttribute("data-mode")); poser(b.getAttribute("data-mode"));
      });
    });
    modes.hidden = false;
  }

  if (typeof module === "object" && module.exports) {
    module.exports = { etat: etat, deplacer: deplacer };
  } else if (racine && racine.document) {
    var magasin = garde(racine);
    brancherModes(racine.document, magasin);
    brancherColonnes(racine.document, magasin);
  }
})(this);
