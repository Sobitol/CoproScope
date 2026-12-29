(function (d, w) {
  "use strict";
  var bloc = d.querySelector("[data-description]");
  if (bloc) {
    var texte = bloc.querySelector("[data-description-texte]"), suite = bloc.querySelector("[data-description-suite]");
    var deborde = function () { return texte.scrollHeight > texte.clientHeight + 1; };
    var mesurer = function () { if (!texte.classList.contains("deplie")) { suite.hidden = !deborde(); } };
    suite.addEventListener("click", function () {
      var ouverte = texte.classList.toggle("deplie");
      suite.setAttribute("aria-expanded", ouverte ? "true" : "false");
      suite.textContent = ouverte ? "réduire" : "lire la suite";
      if (!ouverte) { mesurer(); }
    });
    mesurer();
    w.addEventListener("resize", mesurer);
  }
  [].forEach.call(d.querySelectorAll("[data-reprendre]"), function (bouton) {
    bouton.addEventListener("click", function () {
      var champ = d.querySelector("#fenetre-description textarea[name=texte]");
      if (!champ) { return; }
      champ.value = bouton.getAttribute("data-reprendre");
      champ.focus();
    });
  });
}(document, window));
