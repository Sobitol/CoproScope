(function () {
  "use strict";

  window.V3 = window.V3 || {
    toast: function (texte) {
      var t = document.createElement("div"); t.className = "toast tk-toast"; t.setAttribute("role", "status");
      t.textContent = texte; document.body.appendChild(t); setTimeout(function () { t.remove(); }, 3500);
    },
    dateLongue: function (iso) { return iso ? iso.slice(8, 10) + "/" + iso.slice(5, 7) + "/" + iso.slice(0, 4) : ""; }
  };
  var V3 = window.V3, CANEVAS = (window.CANEVAS = {});
  var SVG = '<svg class="ico" viewBox="0 0 16 16" aria-hidden="true" focusable="false">';
  var ENTONNOIR = SVG + '<path d="M2.5 3h11L9.3 8.2V13l-2.6-1.3V8.2z"/></svg>';
  var CHEVRON = SVG + '<path d="m6 3.5 4.5 4.5L6 12.5"/></svg>';
  function e(t) { var s = document.createElement("span"); s.textContent = String(t); return s.innerHTML; }
  function plier(t) { return String(t || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim(); }
  function nombre(t) { var n = parseFloat(String(t).replace(/\s/g, "").replace(",", ".")); return isNaN(n) ? 0 : n; }
  var INTERVALLE = { date: 1, montant: 1, compte: 1 };

  function Tableau(table) {
    var cle = table.dataset.canevas, cadre = table.closest(".canevas"), pastilles = cadre.querySelector(".cv-pastilles");
    var cols = JSON.parse(table.dataset.colonnes), parK = {}, defaut = [], parties = {}, partsOrdre = [];
    cols.forEach(function (c) {
      parK[c.k] = c; defaut.push(c.k);
      (c.parties || []).forEach(function (p) { parties[p.k] = c.k; partsOrdre.push(p.k); parK[p.k] = { k: p.k, t: p.t, sorte: p.sorte || "texte", defaut: p.defaut }; });
    });
    var etat = { ordre: defaut.slice(), on: {}, tri: null, sens: 0, filtres: {} };

    function majGroupes() { cols.forEach(function (c) { if (c.parties) etat.on[c.k] = c.parties.some(function (p) { return etat.on[p.k]; }); }); }
    function aVoir() {
      cols.forEach(function (c) { if (c.parties) c.parties.forEach(function (p) { etat.on[p.k] = p.defaut !== false; }); else etat.on[c.k] = c.defaut !== false; });
      majGroupes();
    }
    function enOrigine() { return defaut.concat(partsOrdre).every(function (k) { var c = parK[k]; return etat.on[k] === (c.parties ? c.parties.some(function (p) { return p.defaut !== false; }) : c.defaut !== false); }); }
    function feuillesVisibles() { return cols.reduce(function (n, c) { return n + (c.parties ? c.parties.filter(function (p) { return etat.on[p.k]; }).length : (etat.on[c.k] ? 1 : 0)); }, 0); }
    aVoir();
    var pop = document.createElement("div"), ouvert = null, self = this;
    pop.className = "cv-pop"; pop.hidden = true; pop.setAttribute("role", "dialog");
    cadre.appendChild(pop);
    var aucune = document.createElement("p");
    aucune.className = "cv-aucune"; aucune.hidden = true;
    aucune.innerHTML = 'Aucune ligne ne correspond aux filtres. <button type="button" class="lien" data-tout-effacer>Tout effacer</button>';
    cadre.appendChild(aucune);

    function lignes() { return [].slice.call(table.tBodies[0].querySelectorAll("tr.cv-ligne")); }
    function detail(tr) { return table.tBodies[0].querySelector('tr.cv-detail[data-de="' + tr.dataset.id + '"]'); }

    function suites(tr) { return [].slice.call(table.tBodies[0].querySelectorAll('tr.cv-suite[data-de="' + tr.dataset.id + '"]')); }
    function cell(tr, k) { return tr.querySelector((parties[k] ? '[data-part="' : 'td[data-k="') + k + '"]'); }
    function valeur(tr, k) { var c = cell(tr, k); return c ? (c.dataset.val || c.textContent.trim()) : ""; }
    function cleTri(tr, k) {
      var c = cell(tr, k), s = parK[k].sorte;
      if (!c) return "";
      if (s === "montant" || s === "compte") return c.dataset.tri !== undefined ? nombre(c.dataset.tri) : nombre(c.textContent);
      if (s === "date") return c.dataset.tri || "";
      return plier(c.dataset.val || c.textContent);
    }
    function visibles() { return etat.ordre.filter(function (k) { return etat.on[k]; }); }
    lignes().forEach(function (tr, i) { tr.dataset.rang = String(i); });
    var largeurs = {}, ecran = table.dataset.ecran || "", sauvegarde = table.dataset.sauvegarde || "";

    (function ouverture() {
      var ti = (table.dataset.triInitial || "").split(":");
      if (parK[ti[0]]) { etat.tri = ti[0]; etat.sens = Number(ti[1]) > 0 ? 1 : -1; }
    })();
    (function reprendre() {
      var brut = table.dataset.gardees; if (!brut) return;
      var g; try { g = JSON.parse(brut); } catch (erreur) { return; }
      if (!g || !g.ordre) return;
      var vus = {}, connues = g.ordre.filter(function (k) { if (!parK[k] || parties[k] || vus[k]) return false; vus[k] = true; return true; });
      defaut.forEach(function (k) { if (!vus[k]) connues.push(k); });
      etat.ordre = connues;
      (g.masquees || []).forEach(function (k) { if (parK[k]) etat.on[k] = false; });
      majGroupes();
      Object.keys(g.largeurs || {}).forEach(function (k) { if (parK[k]) largeurs[k] = g.largeurs[k]; });
    })();

    function garder() {
      if (!sauvegarde || !ecran) return;
      var corps = new URLSearchParams();
      corps.set("ecran", ecran); corps.set("ordre", etat.ordre.concat(partsOrdre).join(","));
      corps.set("masquees", defaut.concat(partsOrdre).filter(function (k) { return !etat.on[k]; }).join(","));
      corps.set("largeurs", JSON.stringify(largeurs));
      fetch(sauvegarde, { method: "POST", body: corps, credentials: "same-origin" }).then(function (r) {
        if (!r.ok) V3.toast("Le choix des colonnes n'a pas pu être gardé.");
      }, function () { V3.toast("Le choix des colonnes n'a pas pu être gardé."); });
    }
    function reinitialiser() {
      etat.ordre = defaut.slice(); largeurs = {};
      aVoir();
      if (sauvegarde && ecran) {
        var corps = new URLSearchParams(); corps.set("ecran", ecran);

        var coupe = sauvegarde.split("?"), chemin = coupe.shift();
        fetch(chemin + "/retablir" + (coupe.length ? "?" + coupe.join("?") : ""), { method: "POST", body: corps, credentials: "same-origin" }).then(function (r) {
          if (!r.ok) V3.toast("L'affichage d'origine n'a pas pu être rétabli côté serveur.");
        }, function () { V3.toast("L'affichage d'origine n'a pas pu être rétabli côté serveur."); });
      }
    }
    function largeurDe(k) { var l = largeurs[k]; return typeof l === "number" ? l : 0; }

    function retenue(tr) {
      return Object.keys(etat.filtres).every(function (k) {
        var f = etat.filtres[k], s = parK[k].sorte;
        if (s === "categorie") return f.valeurs.indexOf(valeur(tr, k)) >= 0;
        if (s === "date") { var d = cleTri(tr, k); return !!d && (!f.de || d >= f.de) && (!f.a || d <= f.a); }
        if (INTERVALLE[s]) { var n = cleTri(tr, k); return (f.min === "" || n >= nombre(f.min)) && (f.max === "" || n <= nombre(f.max)); }
        var c = cell(tr, k);
        return plier(c ? c.textContent : "").indexOf(plier(f.texte)) >= 0;
      });
    }

    function tete() {
      var rang = table.tHead.rows[0];
      rang.innerHTML = "";
      visibles().forEach(function (k, i) {
        var c = parK[k], th = document.createElement("th"), triable = c.sorte !== "geste", actif = !!etat.filtres[k], puces = "";
        if (c.parties) {
          puces = '<span class="cv-parties' + (c.cote ? " cv-cote" : "") + '">' + c.parties.filter(function (p) { return etat.on[p.k]; }).map(function (p) {
            return '<button type="button" class="cv-tri cv-puce-partie" data-tri-k="' + p.k + '">' + e(p.t) + '<span class="cv-fleche" aria-hidden="true">' +
              (etat.tri === p.k ? (etat.sens > 0 ? "▲" : "▼") : "") + "</span></button>";
          }).join("") + "</span>";
        }
        var sens = etat.tri === k ? (etat.sens > 0 ? "ascending" : "descending") : "none";
        th.scope = "col"; th.dataset.k = k;
        if (largeurDe(k)) { th.style.width = th.style.minWidth = th.style.maxWidth = largeurDe(k) + "px"; }
        if (triable) th.setAttribute("aria-sort", sens);
        if (i === 0) th.className = "cv-premiere";
        th.innerHTML = '<span class="cv-th">' + (triable
          ? '<button type="button" class="cv-tri" draggable="true" data-tri-k="' + k + '">' + e(c.t) +
            '<span class="cv-fleche" aria-hidden="true">' + (sens === "ascending" ? "▲" : sens === "descending" ? "▼" : "") + "</span></button>"
          : '<span class="cv-titre" draggable="true" data-tri-k="' + k + '">' + e(c.t) + "</span>") +
          '<button type="button" class="cv-entonnoir' + (actif ? " actif" : "") + '" data-entonnoir="' + k + '" aria-haspopup="dialog" ' +
          'aria-expanded="false" aria-label="' + (triable ? "Filtrer ou déplacer : " : "Déplacer : ") + e(c.t) + (actif ? ", filtre actif" : "") +
          '">' + ENTONNOIR + '</button></span>' + puces + (c.sous ? '<small class="cv-sous">' + e(c.sous) + "</small>" : "") + '<span class="cv-poignee" data-poignee="' + k + '" role="separator" aria-orientation="vertical" ' +
          'tabindex="0" aria-label="Largeur de la colonne : ' + e(c.t) + '"></span>';
        rang.appendChild(th);
      });
      var plus = document.createElement("th");
      plus.className = "cv-plus";
      plus.innerHTML = '<button type="button" class="cv-plus-b" data-colonnes-pop aria-haspopup="dialog" aria-expanded="false" ' +
        'aria-label="Colonnes affichées">+</button>';
      rang.appendChild(plus);
    }

    function corps() {
      var vis = visibles(), tbody = table.tBodies[0], ordre = lignes(), n = 0;
      ordre.sort(function (a, b) {
        if (etat.tri) {
          var x = cleTri(a, etat.tri), y = cleTri(b, etat.tri);
          var r = (typeof x === "number") ? x - y : String(x).localeCompare(String(y), "fr", { numeric: true });
          if (r) return r * etat.sens;
        }
        return nombre(a.dataset.rang) - nombre(b.dataset.rang);
      });
      ordre.forEach(function (tr) {
        etat.ordre.forEach(function (k) {
          var c = cell(tr, k);
          if (c) { tr.appendChild(c); c.hidden = !etat.on[k]; c.classList.toggle("cv-premiere", k === vis[0]); }
        });
        partsOrdre.forEach(function (pk) { var p = cell(tr, pk); if (p) p.hidden = !etat.on[pk]; });
        var plus = tr.querySelector("td.cv-vide-plus");
        if (!plus) { plus = document.createElement("td"); plus.className = "cv-vide-plus"; }
        tr.appendChild(plus);
        if (tr.hasAttribute("data-depliable")) {
          var b = tr.querySelector(".cv-deplier"), premiere = cell(tr, vis[0]);
          if (!b) {
            b = document.createElement("button"); b.type = "button"; b.className = "cv-deplier"; b.innerHTML = CHEVRON;
            b.setAttribute("aria-expanded", "false"); b.setAttribute("aria-label", "Montrer ce que contient cette ligne");
          }
          if (premiere) premiere.insertBefore(b, premiere.firstChild);
        }
        var ok = retenue(tr);
        tr.hidden = !ok;
        if (ok) n++;
        tbody.appendChild(tr);
        var d = detail(tr);
        if (d) { d.firstElementChild.colSpan = vis.length + 1; d.hidden = !ok || tr.getAttribute("data-ouverte") !== "1"; tbody.appendChild(d); }
        var rangs = suites(tr);
        rangs.forEach(function (r) {
          etat.ordre.forEach(function (k) { var c = cell(r, k); if (c) { r.appendChild(c); c.hidden = !etat.on[k]; } });
          var pleine = r.querySelector("td[data-pleine]");
          if (pleine) { pleine.colSpan = vis.length; }
          r.hidden = !ok; tbody.appendChild(r);
        });
        if (rangs.length) { plus.rowSpan = 1 + rangs.filter(function (r) { return !r.querySelector("td[data-pleine]"); }).length; }
      });
      var zc = cadre.querySelector("[data-cv-compte]");
      if (zc) zc.textContent = n + " " + zc.dataset.mot + (n > 1 ? "s" : "") + " sur " + ordre.length +
        (etat.tri ? " · " + zc.dataset.tri + " " + parK[etat.tri].t.toLowerCase() + (etat.sens > 0 ? " croissant" : " décroissant") : "");
      aucune.hidden = !!n || !ordre.length;
    }

    function resume(k) {
      var f = etat.filtres[k], s = parK[k].sorte;
      if (s === "categorie") return f.valeurs.length ? f.valeurs.join(", ") : "rien";
      if (s === "date") return [f.de && "du " + V3.dateLongue(f.de), f.a && "au " + V3.dateLongue(f.a)].filter(Boolean).join(" ");
      if (INTERVALLE[s]) return [f.min !== "" && "de " + f.min, f.max !== "" && "à " + f.max].filter(Boolean).join(" ");
      return "contient « " + f.texte + " »";
    }
    function montrerPastilles() {
      var ks = Object.keys(etat.filtres);
      pastilles.innerHTML = ks.map(function (k) {
        return '<button type="button" class="cv-pastille" data-retirer-filtre="' + k + '">' + e(parK[k].t + " : " + resume(k)) +
          ' <span aria-hidden="true">×</span><span class="cv-sr"> : retirer ce filtre</span></button>';
      }).join("") + (ks.length ? '<button type="button" class="lien" data-tout-effacer>Tout effacer</button>' : "");
    }
    function compter() {
      var n = lignes().length, b = document.querySelector("#onglet-" + cle + ' [data-nature="compte"]');
      if (b) b.textContent = String(n);
      cadre.querySelector("[data-vide]").hidden = n > 0;
      cadre.querySelector(".cv-cadre").hidden = n === 0;
    }
    function majAria() {
      table.querySelectorAll("[data-entonnoir]").forEach(function (b) { b.setAttribute("aria-expanded", String(ouvert === b.dataset.entonnoir)); });
      var p = table.querySelector("[data-colonnes-pop]");
      if (p) p.setAttribute("aria-expanded", String(ouvert === "+"));
    }
    function rendre() { tete(); corps(); montrerPastilles(); compter(); majAria(); }

    function placer(bouton, largeur) {
      var z = cadre.getBoundingClientRect(), r = bouton.getBoundingClientRect();
      pop.style.top = Math.round(r.bottom - z.top + 4) + "px";
      pop.style.left = Math.max(0, Math.min(Math.round(r.left - z.left), Math.round(z.width - largeur))) + "px";
    }
    function fermer() { pop.hidden = true; ouvert = null; majAria(); }
    function ouvrirFiltre(k) {
      var c = parK[k], s = c.sorte, f = etat.filtres[k], h = '<p class="cv-pop-titre">' + e(c.t) + "</p>", vis = visibles(), i = vis.indexOf(k);
      if (s === "categorie") {
        var n = {};
        lignes().forEach(function (tr) { var v = valeur(tr, k); n[v] = (n[v] || 0) + 1; });
        h += '<fieldset class="cv-cases"><legend>Montrer</legend>' + Object.keys(n).sort(function (a, b) { return a.localeCompare(b, "fr"); })
          .map(function (v) {
            return '<label><input type="checkbox" data-valeur="' + e(v) + '"' + (!f || f.valeurs.indexOf(v) >= 0 ? " checked" : "") + "> " +
              e(v) + ' <span class="discret">(' + n[v] + ")</span></label>";
          }).join("") + "</fieldset>";
      } else if (s === "date") {
        h += '<div class="cv-intervalle"><label>Du <input type="date" data-de value="' + (f ? f.de : "") + '"></label>' +
          '<label>au <input type="date" data-a value="' + (f ? f.a : "") + '"></label></div>';
      } else if (INTERVALLE[s]) {
        h += '<div class="cv-intervalle"><label>De <input type="number" step="any" data-min value="' + (f ? f.min : "") + '"></label>' +
          '<label>à <input type="number" step="any" data-max value="' + (f ? f.max : "") + '"></label></div>';
      } else if (s === "texte") {
        h += '<label class="cv-contient">Contient <input type="search" data-texte value="' + e(f ? f.texte : "") + '"></label>';
      }
      h += '<div class="cv-deplacer"><button type="button" class="lien" data-deplacer="-1"' + (i <= 0 ? " disabled" : "") +
        '>Déplacer à gauche</button><button type="button" class="lien" data-deplacer="1"' + (i >= vis.length - 1 ? " disabled" : "") +
        ">Déplacer à droite</button></div>";
      pop.innerHTML = h; pop.dataset.k = k; pop.hidden = false; ouvert = k;
      placer(table.querySelector('[data-entonnoir="' + k + '"]'), 270);
      majAria();
      var premier = pop.querySelector("input, button:not([disabled])");
      if (premier) premier.focus();
    }
    function ouvrirColonnes() {
      var origine = etat.ordre.join() === defaut.join() && enOrigine();
      function caseDe(k) { return '<label><input type="checkbox" data-col="' + k + '"' + (etat.on[k] ? " checked" : "") + "> " + e(parK[k].t) + "</label>"; }
      pop.innerHTML = '<p class="cv-pop-titre">Colonnes affichées</p><p class="discret">Glissez une tête de colonne pour la déplacer.</p>' +
        '<ul class="cv-cols">' + etat.ordre.map(function (k) {
          var c = parK[k];
          return c.parties ? '<li class="cv-groupe"><span class="cv-groupe-titre">' + e(c.t) + "</span><ul>" + c.parties.map(function (p) { return "<li>" + caseDe(p.k) + "</li>"; }).join("") + "</ul></li>"
            : "<li>" + caseDe(k) + "</li>";
        }).join("") + '</ul><button type="button" class="lien" data-retablir' + (origine ? " disabled" : "") + ">Réinitialiser l'affichage</button>";
      pop.dataset.k = "+"; pop.hidden = false; ouvert = "+";
      placer(table.querySelector("[data-colonnes-pop]"), 250);
      majAria();
      var c = pop.querySelector("input");
      if (c) c.focus();
    }
    function deplacer(k, pas) {
      var vis = visibles(), j = vis.indexOf(k) + pas;
      if (j < 0 || j >= vis.length) return;
      etat.ordre.splice(etat.ordre.indexOf(k), 1);
      var b = etat.ordre.indexOf(vis[j]);
      etat.ordre.splice(pas < 0 ? b : b + 1, 0, k);
      rendre(); garder();
    }
    function lireFiltre() {
      var k = pop.dataset.k;
      if (!k || k === "+") return;
      var s = parK[k].sorte, f = null;
      if (s === "categorie") {
        var cases = [].slice.call(pop.querySelectorAll("[data-valeur]")), pris = cases.filter(function (c) { return c.checked; });
        if (pris.length < cases.length) f = { valeurs: pris.map(function (c) { return c.dataset.valeur; }) };
      } else if (s === "date") {
        var de = pop.querySelector("[data-de]").value, a = pop.querySelector("[data-a]").value;
        if (de || a) f = { de: de, a: a };
      } else if (INTERVALLE[s]) {
        var mi = pop.querySelector("[data-min]").value, ma = pop.querySelector("[data-max]").value;
        if (mi !== "" || ma !== "") f = { min: mi, max: ma };
      } else {
        var t = pop.querySelector("[data-texte]").value.trim();
        if (t) f = { texte: t };
      }
      if (f) etat.filtres[k] = f; else delete etat.filtres[k];
      rendre();
    }

    pop.addEventListener("input", function (ev) { if (!ev.target.closest("[data-col]")) lireFiltre(); });
    pop.addEventListener("change", function (ev) {
      var c = ev.target.closest("[data-col]");
      if (!c) { lireFiltre(); return; }
      if (!c.checked && feuillesVisibles() <= 1) { c.checked = true; V3.toast("Il faut garder au moins une colonne."); return; }
      etat.on[c.dataset.col] = c.checked; majGroupes();
      rendre(); garder(); ouvrirColonnes();
      var m = pop.querySelector('[data-col="' + c.dataset.col + '"]');
      if (m) m.focus();
    });
    pop.addEventListener("click", function (ev) {
      ev.stopPropagation();
      var d = ev.target.closest("[data-deplacer]");
      if (d && !d.disabled) { var k = pop.dataset.k; deplacer(k, nombre(d.dataset.deplacer)); ouvrirFiltre(k); return; }
      if (ev.target.closest("[data-retablir]")) { reinitialiser(); rendre(); ouvrirColonnes(); }
    });
    table.tHead.addEventListener("click", function (ev) {
      var t = ev.target.closest(".cv-tri");
      if (t) {
        var k = t.dataset.triK;
        if (etat.tri !== k) { etat.tri = k; etat.sens = 1; } else if (etat.sens > 0) etat.sens = -1; else { etat.tri = null; etat.sens = 0; }
        rendre();
        var nb = table.querySelector('.cv-tri[data-tri-k="' + k + '"]');
        if (nb) nb.focus();
        return;
      }
      var f = ev.target.closest("[data-entonnoir]");
      if (f) { ev.stopPropagation(); if (ouvert === f.dataset.entonnoir) fermer(); else ouvrirFiltre(f.dataset.entonnoir); return; }
      if (ev.target.closest("[data-colonnes-pop]")) { ev.stopPropagation(); if (ouvert === "+") fermer(); else ouvrirColonnes(); }
    });
    table.tHead.addEventListener("dragstart", function (ev) {
      var s = ev.target.closest && ev.target.closest("[data-tri-k]");
      if (!s || parties[s.dataset.triK]) return;
      ev.dataTransfer.setData("text/x-colonne", s.dataset.triK);
      ev.dataTransfer.effectAllowed = "move";
    });
    table.tHead.addEventListener("dragover", function (ev) { if (ev.target.closest && ev.target.closest("th[data-k]")) ev.preventDefault(); });
    table.tHead.addEventListener("drop", function (ev) {
      var th = ev.target.closest && ev.target.closest("th[data-k]"), k = ev.dataTransfer.getData("text/x-colonne");
      if (!th || !parK[k] || k === th.dataset.k) return;
      ev.preventDefault();
      var r = th.getBoundingClientRect();
      etat.ordre.splice(etat.ordre.indexOf(k), 1);
      var b = etat.ordre.indexOf(th.dataset.k);
      etat.ordre.splice(ev.clientX > r.left + r.width / 2 ? b + 1 : b, 0, k);
      rendre(); garder();
    });

    var BORNES = { min: 48, max: 800 };
    function regler(k, px) {
      px = Math.round(Math.min(BORNES.max, Math.max(BORNES.min, px)));
      largeurs[k] = px;
      var th = table.tHead.querySelector('th[data-k="' + k + '"]');
      if (th) th.style.width = th.style.minWidth = th.style.maxWidth = px + "px";
    }
    table.tHead.addEventListener("pointerdown", function (ev) {
      var p = ev.target.closest && ev.target.closest("[data-poignee]");
      if (!p) return;
      ev.preventDefault();
      var k = p.dataset.poignee, th = p.closest("th"), x0 = ev.clientX, l0 = th.getBoundingClientRect().width;
      function bouger(m) { regler(k, l0 + m.clientX - x0); }
      function lacher() { document.removeEventListener("pointermove", bouger); document.removeEventListener("pointerup", lacher); garder(); }
      document.addEventListener("pointermove", bouger); document.addEventListener("pointerup", lacher);
    });
    table.tHead.addEventListener("dblclick", function (ev) {
      var p = ev.target.closest && ev.target.closest("[data-poignee]");
      if (!p) return;
      var k = p.dataset.poignee, th = p.closest("th");
      delete largeurs[k]; th.style.width = th.style.minWidth = th.style.maxWidth = ""; garder();
    });
    table.tHead.addEventListener("keydown", function (ev) {
      var p = ev.target.closest && ev.target.closest("[data-poignee]");
      if (!p || (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight")) return;
      ev.preventDefault();
      var k = p.dataset.poignee, th = p.closest("th");
      regler(k, th.getBoundingClientRect().width + (ev.key === "ArrowRight" ? 16 : -16)); garder();
    });
    function basculer(tr) {
      var d = detail(tr);
      if (!d) return;
      var o = tr.getAttribute("data-ouverte") !== "1", b = tr.querySelector(".cv-deplier");
      tr.setAttribute("data-ouverte", o ? "1" : "0");
      d.hidden = !o;
      if (b) { b.setAttribute("aria-expanded", String(o)); b.setAttribute("aria-label", (o ? "Cacher" : "Montrer") + " ce que contient cette ligne"); }
    }
    table.tBodies[0].addEventListener("click", function (ev) {
      var tr = ev.target.closest("tr.cv-ligne[data-depliable]");
      if (!tr) return;
      if (ev.target.closest(".cv-deplier, [data-deplier-ligne]") || !ev.target.closest("a, button, input, select, label")) basculer(tr);
    });
    cadre.addEventListener("click", function (ev) {
      var r = ev.target.closest("[data-retirer-filtre]");
      if (r) { delete etat.filtres[r.dataset.retirerFiltre]; rendre(); var p = pastilles.querySelector("button") || table.querySelector(".cv-tri"); if (p) p.focus(); return; }
      if (ev.target.closest("[data-tout-effacer]")) { etat.filtres = {}; rendre(); var t = table.querySelector(".cv-tri"); if (t) t.focus(); }
    });
    document.addEventListener("click", function (ev) { if (!pop.hidden && !pop.contains(ev.target)) fermer(); });
    document.addEventListener("keydown", function (ev) {
      if (ev.key !== "Escape" || pop.hidden) return;
      var k = ouvert;
      fermer();
      var b = table.querySelector(k === "+" ? "[data-colonnes-pop]" : '[data-entonnoir="' + k + '"]');
      if (b) b.focus();
    });

    self.ajouter = function (cellules, options) {
      var o = options || {}, tr = document.createElement("tr"), tbody = table.tBodies[0];
      tr.className = "cv-ligne maquette-ajout";
      tr.dataset.id = o.id || ("ajout-" + lignes().length + "-" + Date.now());
      cols.forEach(function (c) {
        var td = document.createElement("td"), v = cellules[c.k];
        td.dataset.k = c.k;
        if (v && typeof v === "object") {
          td.innerHTML = v.html;
          if (v.tri !== undefined) td.dataset.tri = v.tri;
          if (v.val !== undefined) td.dataset.val = v.val;
        } else td.innerHTML = v || '<span class="discret">—</span>';
        tr.appendChild(td);
      });
      if (o.enTete) { lignes().forEach(function (x) { x.dataset.rang = String(nombre(x.dataset.rang) + 1); }); tr.dataset.rang = "0"; }
      else tr.dataset.rang = String(lignes().length);
      tbody.appendChild(tr);
      rendre();
      return tr;
    };
    self.retirer = function (tr) { var d = detail(tr); if (d) d.remove(); tr.remove(); rendre(); };
    self.lignes = lignes;
    self.viser = function (id) {
      var tr = table.tBodies[0].querySelector('tr.cv-ligne[data-id="' + id + '"]');
      if (!tr) return false;
      if (tr.hidden) { etat.filtres = {}; rendre(); }
      table.querySelectorAll("tr.repere").forEach(function (x) { x.classList.remove("repere"); });
      tr.classList.add("repere");
      tr.tabIndex = -1;
      tr.scrollIntoView({ block: "nearest" });
      tr.focus({ preventScroll: true });
      return true;
    };
    rendre();
  }

  document.querySelectorAll("table[data-canevas]").forEach(function (t) { CANEVAS[t.dataset.canevas] = new Tableau(t); });
})();
