(function (d, w) {
  "use strict";

  var GARDE_SON_GESTE = "a, button, input, select, textarea, label, [contenteditable], [data-ouvrir-fenetre]";

  d.addEventListener("dblclick", function (e) {
    var zone = e.target.closest ? e.target.closest("[data-modifiable]") : null;
    if (!zone || e.target.closest(GARDE_SON_GESTE)) { return; }
    var crayon = d.querySelector('[data-ouvrir-fenetre="' + zone.getAttribute("data-modifiable") + '"]');
    if (!crayon) { return; }
    var selection = w.getSelection ? w.getSelection() : null;
    if (selection && selection.removeAllRanges) { selection.removeAllRanges(); }
    crayon.click();
  });

  d.addEventListener("keydown", function (e) {
    if (e.key !== "Enter" || !(e.ctrlKey || e.metaKey) || e.defaultPrevented || !e.target.closest) { return; }
    var formulaire = e.target.closest(".fenetre form");
    if (!formulaire) { return; }
    e.preventDefault();
    if (formulaire.requestSubmit) { formulaire.requestSubmit(); } else { formulaire.submit(); }
  });
}(document, window));
