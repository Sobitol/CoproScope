(function () {
  "use strict";
  var page = document.getElementById("tk-page");
  if (!page) { return; }
  var tableau = page.querySelector("table.liste");

  function sans_accent(texte) {
    return texte.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  }

  page.querySelectorAll("input[data-adresse]").forEach(function (c) {
    c.addEventListener("change", function () { window.location.href = c.getAttribute("data-adresse"); });
  });
  var type = page.querySelector("select[data-adresse-type]");
  if (type) {
    type.addEventListener("change", function () {
      var url = new URL(window.location.href);
      if (type.value) { url.searchParams.set("t", type.value); } else { url.searchParams.delete("t"); }
      window.location.href = url.toString();
    });
  }
  if (!tableau) { return; }

  function deplier(bouton, ouvrir) {
    var ligne = bouton.closest("tr");
    var detail = document.getElementById(bouton.getAttribute("aria-controls"));
    if (!detail) { return; }
    bouton.setAttribute("aria-expanded", ouvrir ? "true" : "false");
    detail.hidden = !ouvrir;
    ligne.classList.toggle("deplie-ouvert", ouvrir);
  }
  tableau.addEventListener("click", function (e) {
    var b = e.target.closest("button.fleche");
    if (b) { deplier(b, b.getAttribute("aria-expanded") !== "true"); }
  });
  var replier = page.querySelector("[data-replier]");
  if (replier) {
    replier.addEventListener("click", function () {
      tableau.querySelectorAll("button.fleche[aria-expanded=true]").forEach(function (b) { deplier(b, false); });
    });
  }

  var corps = tableau.querySelector("tbody");
  var paires = Array.prototype.map.call(corps.querySelectorAll("tr.tk-ligne"), function (l) {
    return { ligne: l, detail: document.getElementById("d-" + l.getAttribute("data-num")) };
  });
  var ordre_serveur = paires.slice();
  var tri = { col: "", sens: 0 };
  tableau.querySelectorAll("th button.tri").forEach(function (b) {
    b.addEventListener("click", function () {
      var col = b.getAttribute("data-trier");
      tri.sens = tri.col === col ? (tri.sens + 1) % 3 : 1;
      tri.col = tri.sens ? col : "";
      tableau.querySelectorAll("th[aria-sort]").forEach(function (t) { t.removeAttribute("aria-sort"); });
      var liste = ordre_serveur.slice();
      if (tri.sens) {
        var cle = "data-t-" + col;
        liste.sort(function (x, y) {
          var a = x.ligne.getAttribute(cle) || "", z = y.ligne.getAttribute(cle) || "";
          return a.localeCompare(z, "fr", { numeric: true }) * (tri.sens === 1 ? 1 : -1);
        });
        b.closest("th").setAttribute("aria-sort", tri.sens === 1 ? "ascending" : "descending");
      }
      liste.forEach(function (p) { corps.appendChild(p.ligne); if (p.detail) { corps.appendChild(p.detail); } });
    });
  });

  var bouton_col = tableau.querySelector("button.plus-col");
  var pop = document.getElementById("colonnes");
  var compte = bouton_col.querySelector(".masquees");
  function appliquer() {
    var masquees = 0;
    pop.querySelectorAll("input[type=checkbox]").forEach(function (c) {
      var col = c.value;
      if (!c.checked) { masquees += 1; }
      tableau.querySelectorAll('[data-col="' + col + '"]').forEach(function (cel) {
        if (c.checked) { cel.removeAttribute("data-masquee"); } else { cel.setAttribute("data-masquee", ""); }
      });
    });
    compte.textContent = String(masquees);
    compte.hidden = masquees === 0;
    tableau.querySelectorAll("tr.deplie td").forEach(function (td) {
      td.colSpan = tableau.querySelectorAll("thead th:not([data-masquee])").length;
    });
  }

  function placer_colonnes() {
    var r = bouton_col.getBoundingClientRect(), vue = document.documentElement;
    pop.style.left = "0px";
    pop.style.top = "0px";
    pop.style.maxHeight = "";
    var large = pop.offsetWidth, haut = pop.offsetHeight;
    var y = Math.max(8, Math.min(Math.round(r.bottom + 4), vue.clientHeight - 8 - haut));
    pop.style.left = Math.max(8, Math.min(Math.round(r.right - large), vue.clientWidth - 8 - large)) + "px";
    pop.style.top = y + "px";
    pop.style.maxHeight = (vue.clientHeight - 8 - y) + "px";
  }
  function fermer_colonnes() { pop.hidden = true; bouton_col.setAttribute("aria-expanded", "false"); }
  function suivre_colonnes(e) { if (!pop.hidden && !(e && pop.contains(e.target))) { placer_colonnes(); } }
  pop.addEventListener("change", function () { appliquer(); suivre_colonnes(); });
  bouton_col.addEventListener("click", function () {
    var ouvert = bouton_col.getAttribute("aria-expanded") === "true";
    bouton_col.setAttribute("aria-expanded", ouvert ? "false" : "true");
    pop.hidden = ouvert;
    if (!ouvert) { placer_colonnes(); }
  });
  window.addEventListener("scroll", suivre_colonnes, true);
  window.addEventListener("resize", function () { suivre_colonnes(); });
  document.addEventListener("click", function (e) {
    if (!pop.hidden && !pop.contains(e.target) && !bouton_col.contains(e.target)) { fermer_colonnes(); }
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && !pop.hidden) { pop.hidden = true; bouton_col.setAttribute("aria-expanded", "false"); bouton_col.focus(); }
  });
  appliquer();

  var champ = page.querySelector("input[data-filtre-liste]");
  if (champ) {
    champ.addEventListener("input", function () {
      var mots = sans_accent(champ.value).split(/\s+/).filter(Boolean);
      paires.forEach(function (p) {
        var texte = sans_accent(p.ligne.getAttribute("data-cherche") || "");
        var garde = mots.every(function (m) { return texte.indexOf(m) !== -1; });
        p.ligne.hidden = !garde;
        if (p.detail && !garde) { p.detail.hidden = true; }
      });
    });
  }
})();
