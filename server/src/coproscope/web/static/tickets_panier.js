(function () {
  "use strict";
  var form = document.querySelector("form[data-panier]");
  if (!form) { return; }
  var texte = form.querySelector("[data-panier-texte]"), ecrira = form.querySelector("[data-panier-ecrira]");
  var copie = form.querySelector("[data-panier-copie]"), noter = form.querySelector("[data-noter]");
  var cases = [].slice.call(form.querySelectorAll("input[type=checkbox][data-texte]"));
  var joindre = form.querySelector("[data-joindre-historique]");
  var champDate = form.querySelector("input[name=date]"), jeton = form.getAttribute("data-jour"), aujourdhui = form.getAttribute("data-aujourdhui");

  function jourDit() {
    var v = champDate ? champDate.value : "";
    return /^\d{4}-\d{2}-\d{2}$/.test(v) ? v.slice(8, 10) + "/" + v.slice(5, 7) + "/" + v.slice(0, 4) : aujourdhui;
  }
  function cochees() { return cases.filter(function (c) { return c.checked; }); }
  function recomposer() {
    var retenues = cochees(), avec = !!(joindre && joindre.checked);

    texte.value = form.getAttribute("data-entete") + retenues.map(function (c, i) {
      var ticket = c.getAttribute("data-ticket"), bloc = c.getAttribute("data-historique") || "";
      var derniere = !retenues.slice(i + 1).some(function (d) { return d.getAttribute("data-ticket") === ticket; });
      return c.getAttribute("data-texte") + "\n" + (avec && derniere ? bloc : "");
    }).join("") + form.getAttribute("data-pied");
    ecrira.textContent = "";
    retenues.forEach(function (c) {
      var li = document.createElement("li");
      li.textContent = c.getAttribute("data-ecrira").split(jeton).join(jourDit());
      ecrira.appendChild(li);
    });
    if (noter) { noter.disabled = retenues.length === 0; }
    copie.textContent = "";
  }
  function etape(nom) {
    [].forEach.call(form.querySelectorAll("[data-etape]"), function (e) { e.hidden = e.getAttribute("data-etape") !== nom; });
    [].forEach.call(form.querySelectorAll("[data-pied-etape]"), function (e) { e.hidden = e.getAttribute("data-pied-etape") !== nom; });
  }
  function copier() {
    texte.focus();
    texte.select();
    var dit = "Copie impossible d'ici : le texte est sélectionné, copiez-le avec Ctrl+C.";
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(texte.value).then(function () { copie.textContent = "Texte copié."; }, function () { copie.textContent = dit; });
        return;
      }
      copie.textContent = document.execCommand("copy") ? "Texte copié." : dit;
    } catch (e) { copie.textContent = dit; }
  }
  cases.forEach(function (c) { c.addEventListener("change", recomposer); });
  if (joindre) { joindre.addEventListener("change", recomposer); }
  if (champDate) { champDate.addEventListener("input", recomposer); champDate.addEventListener("change", recomposer); }
  form.addEventListener("click", function (e) {
    if (e.target.closest("[data-copier]")) { copier(); }
    else if (e.target.closest("[data-noter]")) { recomposer(); etape("noter"); }
    else if (e.target.closest("[data-retour]")) { etape("choix"); }
  });
  document.addEventListener("click", function (e) { if (e.target.closest("[data-ouvrir-fenetre=panier]")) { etape("choix"); } });
  recomposer();
  etape("choix");
})();
