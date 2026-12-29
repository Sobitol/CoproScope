(function (w) {
  "use strict";

  var LIEN = { document: "Document rattaché", ticket: "Ticket lié", interlocuteur: "Entreprise qui intervient", main: "Entreprise ajoutée à la main" };
  w.CSNotePhrases = {
    liste: "Suggestions de la note",
    pastilles: "Ce que la note relie",
    barre: "Ajouter à la note",
    retirer: function (dit) { return "Retirer : " + dit; },
    pastille: function (objet, nature) {
      if (objet.genre === "demande") {
        var dit = nature ? (objet.nombre === 1 ? nature.un : objet.nombre + " " + nature.plusieurs) : String(objet.nombre);
        return objet.au_syndic === false ? "Pièce attendue : " + (nature ? nature.nom : "") : dit + " à demander au syndic";
      }
      if (objet.mot) { return objet.mot + " : " + objet.libelle; }
      if (objet.genre === "interlocuteur") { return (objet.interlocuteur ? LIEN.interlocuteur : LIEN.main) + " : " + objet.libelle; }
      return (LIEN[objet.genre] || "") + " : " + objet.libelle;
    },
    abandon: "Abandonner cette note ? Échap encore pour l'abandonner, ou continuez à écrire.",
    entreprises: "Entreprises connues de la copropriété",
    aLaMain: function (nom) { return "Introuvable ? Ajouter « " + nom + " » à la main"; },
    aLaMainDetail: "écrit le nom dans la note et crée l'entreprise, ajoutée à la main",
    nonRelie: "Le texte tapé reste dans la note, sans lien.",
    pasIci: function (nom, ou) { return "« " + nom + " » n'agit pas ici : il agit dans " + ou + "."; },
    aVenir: function (nom) { return "« " + nom + " » : à venir."; },

    aVenirCourt: function (court) { return "à venir · " + court; },
    auClavier: function (nom, touche) { return "« " + nom + " » se fait au clavier : " + touche + "."; },
    pasDeNombre: "Un nombre de 1 à 99 dit combien de pièces, puis les lettres de la pièce (« %2devis »).",
    touches: [["↑ ↓", "parcourir"], ["Entrée", "choisir"], ["Échap", "fermer"]],
    enregistree: "Enregistrement en cours…",
    sansTexte: "La note est vide : écrivez quelque chose, ou posez une tâche, une pièce à demander ou un lien.",

    case: "☐ "
  };
}(window));
