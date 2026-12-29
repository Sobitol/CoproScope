(function (w) {
  "use strict";
  var MODES = { exact: "mot exact", pluriel: "singulier ou pluriel", debut_de_mot: "début de mot", approchant: "mot proche, une faute de frappe est possible" };
  var CHAMPS = {
    "libellé": "le libellé", titre: "le titre", objet: "l'objet", "numéro": "le numéro", "nature de la pièce": "la nature de la pièce", "type du registre": "le type du registre",
    date: "la date", "référence": "la référence", zone: "la zone", rubrique: "la rubrique", motif: "le motif", ouverture: "la date d'ouverture", "état": "l'état", nom: "le nom", "catégorie": "la catégorie",
    touche: "la touche", nature: "la nature", "rôle": "le rôle", lots: "les lots", "clé": "la clé", exercice: "l'exercice"
  };
  var CAS_VIDES = {
    rien_trouve: "Rien trouvé : essayez d'autres mots.",
    base_vide: "Le dossier ne contient encore rien à chercher ici.",
    requete_vide: "Tapez un mot à chercher.",
    sous_le_seuil: "Tapez encore une lettre.",
    approchants_seulement: "Rien ne correspond exactement : voici des réponses proches.",
    non_lu: "La recherche ne lit pas encore ce que cette liste cherche."
  };

  var UNITES = { jour: ["jour", "jours", false], semaine: ["semaine", "semaines", true], mois: ["mois", "mois", false], an: ["année", "années", true] };

  function enPhrase(phrase) { return /^[A-ZÀ-ÖØ-Þ]{2}/.test(phrase) ? phrase : phrase.charAt(0).toLowerCase() + phrase.slice(1); }
  var DITS = {
    parenthese_fermee_en_fin: function () { return "La parenthèse ouverte est fermée à la fin de ce qui est tapé."; },
    parenthese_en_trop: function () { return "Une parenthèse fermante de trop est ignorée."; },
    guillemet_ferme_en_fin: function () { return "Le guillemet ouvert va jusqu'à la fin de ce qui est tapé."; },

    signe_pas_lu: function (quoi, apres) {
      return apres ? "« " + quoi.charAt(0) + " » " + apres + " : pas encore." : "« " + quoi + " » n'est pas encore lu : il n'est pas cherché.";
    },
    comparaison_pas_lue: function (quoi) { return "« " + quoi + " » : comparaison pas encore lue, elle n'est pas cherchée."; },
    duree_pas_lue: function (quoi) { return "« " + quoi + " » : durée pas lue, ces mots sont cherchés tels quels."; }
  };
  var ETATS_DE_SOURCE = {
    absente: "pas encore de données, rien n'a été cherché de ce côté.",
    illisible: "lecture impossible, la recherche est incomplète de ce côté."
  };
  w.CSRecherchePhrases = {
    declencheur: "Rechercher… (Ctrl+K)",
    champ: "Un ticket, une pièce, un mot du dossier…",
    champRebond: "Chercher parmi ce qui est relié…",
    recents: "Récemment ouverts",
    recentsVides: "Rien d'ouvert pour l'instant. Tapez un mot, « / » pour voir les filtres, « § » pour en poser un.",
    filtreSeul: "Un filtre est posé : tapez un mot à chercher. La liste de tout ce qui répond à un filtre seul n'est pas encore rendue par le moteur.",
    aucunFiltre: "Aucun filtre ne commence ainsi : ces lettres sont cherchées comme du texte.",
    nonRenseigne: "non renseigné",
    pourquoiNonRenseigne: function (raison) { return "Non renseigné : " + (raison || "le modèle de données ne le porte pas encore") + ". Rien n'est deviné."; },
    plusLente: "Recherche plus lente : l'index de secours est utilisé.",
    coupee: "La demande a été raccourcie (200 caractères et 8 mots au plus) : la fin n'est pas cherchée.",
    approchantsCoupes: "D'autres réponses approchantes ne sont pas montrées.",
    erreurReseau: "La recherche n'a pas répondu. Réessayez dans un instant.",
    erreurRefus: "La recherche a refusé la demande.",

    refus: function (donnees) {
      var cles = ["erreur", "message"], i, texte;
      for (i = 0; i < cles.length; i++) {
        texte = donnees && typeof donnees === "object" ? donnees[cles[i]] : null;
        if (typeof texte === "string" && texte.trim()) { return texte.trim(); }
      }
      return w.CSRecherchePhrases.erreurRefus;
    },
    unResultat: "1 résultat",
    resultats: function (n, auMoins) { return (auMoins ? "au moins " : "") + n + " résultats"; },
    resteNonMontre: function (n, titre, auMoins) { return "… " + (auMoins ? "au moins " : "") + n + " autres, non montrés : " + titre.toLowerCase() + ". Précisez les mots pour les voir."; },

    motSansReponse: function (mots, lues) {
      var dits = mots.map(function (m) { return "« " + m + " »"; }).join(", "), noms = (lues || []).map(function (t) { return "les " + t.toLowerCase(); });
      if (!noms.length) { return dits + " : rien n'a pu être cherché, aucune source n'est lue pour l'instant."; }
      return dits + (mots.length > 1 ? " ne correspondent" : " ne correspond") + " à rien dans " +
        (noms.length > 1 ? noms.slice(0, -1).join(", ") + " " + w.CSRecherchePhrases.et + " " + noms[noms.length - 1] : noms[0]) + ".";
    },

    nomsDe: function (l, titresDuGroupe) {
      return l.cibles.map(function (c, i) { return (l.titres && l.titres[i]) || (titresDuGroupe && titresDuGroupe[c]) || CHAMPS[c] || c; });
    },
    lu: function (sorte, quoi, noms) {
      var dit = (noms || []).join(" " + w.CSRecherchePhrases.et + " ");
      if (sorte === "type_par_signe") { return "« " + quoi + " » lu comme le type : " + dit + "."; }
      if (sorte === "type_en_mot") { return "« " + quoi + " » lu comme le type : " + dit + "."; }
      return "";
    },
    propose: function (sorte, quoi, noms) {
      if (sorte !== "proposition_type" && sorte !== "proposition_valeur") { return ""; }
      return "« " + quoi + " » peut aussi se lire : " + (noms || []).join(", ") + " (rien n'est posé).";
    },

    dit: function (sorte, quoi, apres) { return DITS[sorte] ? DITS[sorte](quoi, apres) : "Une partie de ce qui est tapé n'est pas lue."; },

    depuis: function (quantite, unite) {
      var u = UNITES[unite];
      if (!u) { return "daté de la durée tapée"; }
      if (quantite === 0) { return "daté d'aujourd'hui"; }
      if (quantite === 1) { return "daté " + (u[2] ? "de la dernière " : "du dernier ") + u[0]; }
      return "daté des " + quantite + (u[2] ? " dernières " : " derniers ") + u[1];
    },

    regroupement: function (noeud, texte, devant) {
      var Q = function (a, b) { return "« " + texte.slice(a, b) + " »"; };

      if (devant) { noeud = { genre: "et", elements: [{ genre: "devant" }].concat(noeud.genre === "et" ? noeud.elements : [noeud]) }; }
      var plusieursMots = function (n) { return n.genre === "mots" && n.places.length > 1; };
      var groupe = function (n, enParenthese) { var dit = dire(n); return dit && enParenthese(n) ? "(" + dit + ")" : dit; };
      function dire(n) {
        var dits;
        if (n.genre === "devant") { return devant; }
        if (n.genre === "mots") { return n.places.map(function (p) { return Q(p[0], p[1]); }).join(" " + w.CSRecherchePhrases.et + " "); }
        if (n.genre === "phrase" || n.genre === "valeur") { return Q(n.debut, n.fin); }
        if (n.genre === "signe") {
          var nom = n.phrase ? enPhrase(n.phrase) : "le signe « " + n.signe + " »";

          return n.seul ? nom : (texte.slice(n.debut + 1, n.fin) ? nom + " " + Q(n.debut + 1, n.fin) : "");
        }
        if (n.genre === "depuis") { return w.CSRecherchePhrases.depuis(n.quantite, n.unite); }
        if (n.genre === "sans") { return "sans " + groupe(n.element, function (x) { return x.genre === "ou" || x.genre === "et" || plusieursMots(x); }); }
        if (n.genre === "ou") {
          dits = n.elements.map(function (x) { return groupe(x, function (y) { return y.genre === "et" || plusieursMots(y); }); }).filter(Boolean);
          return dits.join(" " + w.CSRecherchePhrases.ou + " ");
        }
        if (n.genre === "et") {
          var positifs = n.elements.filter(function (x) { return x.genre !== "sans" && x.genre !== "depuis"; }), autres = n.elements.filter(function (x) { return x.genre === "sans" || x.genre === "depuis"; });
          dits = [positifs.map(function (x) { return groupe(x, function (y) { return y.genre === "ou"; }); }).filter(Boolean).join(" " + w.CSRecherchePhrases.et + " ")]
            .concat(autres.map(dire)).filter(Boolean);
          return dits.join(", ");
        }
        return "";
      }
      return dire(noeud);
    },
    combinaisonSansReponse: "Rien ne répond à cette combinaison : retirez-en une partie pour voir ce qui reste.",
    annulerLecture: "Chercher comme un mot",
    aussiMot: function (mot) { return "Chercher aussi « " + mot + " » comme mot"; },
    motQuiAttend: function (mot) { return "« " + mot + " » : tapez encore une lettre."; },
    aucunePorteTous: "Aucune réponse ne porte tous vos mots.",
    zeroAvec: function (dit, n) { return "0 avec " + dit + " ; " + n + " sans. "; },
    retirer: function (n) { return n > 1 ? "Retirer les pastilles ?" : "Retirer la pastille ?"; },
    cherche: "Cherche : ",
    agirSur: "Agir sur : ",
    ou: "ou",
    et: "et",
    deuxTypes: "Deux types : la liste montre l'un OU l'autre.",
    rebondRien: "Non renseigné : le moteur ne rend pas encore les objets reliés à celui-ci. Maj+Tab revient en arrière.",
    aucuneAction: "Aucune action ne répond à ces lettres. Retour arrière pour les effacer, ou Échap pour revenir à la recherche.",
    actionUneSeule: "« Ouvrir la fiche » ne se lance que sur une fiche : choisissez-en une seule.",
    aucuneActionDeplus: "Les autres actions (relancer, préparer un envoi) arrivent avec leur lot : elles ne sont pas encore branchées.",
    pasDeLien: "Ce résultat n'a pas de page à ouvrir.",
    filtres: "filtres",
    groupes: { types: "Types", valeurs: "Filtres à valeur", modele: "Dépendent du modèle de données" },

    nonLu: function (titres) {
      var noms = (titres || []).map(function (t) { return "les " + t.toLowerCase(); });
      if (!noms.length) { return CAS_VIDES.non_lu; }
      return "La recherche ne lit pas encore " + (noms.length > 1 ? noms.slice(0, -1).join(", ") + " " + w.CSRecherchePhrases.et + " " + noms[noms.length - 1] : noms[0]) +
        ". Le texte tapé reste dans la note, sans lien.";
    },

    nonLuEnPlus: function (titres) {
      var noms = (titres || []).map(function (t) { return "les " + t.toLowerCase(); });
      if (!noms.length) { return ""; }
      return "La recherche ne lit pas encore " + (noms.length > 1 ? noms.slice(0, -1).join(", ") + " " + w.CSRecherchePhrases.et + " " + noms[noms.length - 1] : noms[0]) + ".";
    },
    sourceRendue: function (titre, etat) { return ETATS_DE_SOURCE[etat] ? titre + " : " + ETATS_DE_SOURCE[etat] : ""; },
    casVide: function (code) { return CAS_VIDES[code] || "Aucune réponse."; },
    mode: function (code) { return MODES[code] || "mot reconnu"; },

    trouveDans: function (champ, mode) {
      var dit = CHAMPS[champ] || "le champ « " + champ + " »";
      return "Trouvé dans " + dit + (mode && mode !== "exact" ? " (" + MODES[mode] + ")" : "");
    },
    ticketNonRenseigne: [["Lieu", "lieu"], ["Qui répare", "reparateur"], ["Attend", "attente"]],
    choisis: function (n) { return n + (n > 1 ? " choisis" : " choisi"); },
    touches: {
      liste: [["↑ ↓", "parcourir"], ["Entrée", "ouvrir"], ["Tab", "rebondir"], ["Maj+Entrée", "choisir"], ["/", "les filtres"], ["§", "poser un filtre"], ["$", "les actions"], ["Échap", "fermer"]],
      rebond: [["↑ ↓", "parcourir"], ["Tab", "rebondir encore"], ["Maj+Tab", "revenir d'un cran"], ["Échap", "fermer"]],
      menu: [["↑ ↓ ← →", "choisir un filtre"], ["Entrée", "le poser"], ["Échap", "fermer la liste"]],
      actions: [["↑ ↓ ← →", "choisir une action"], ["Entrée", "la lancer"], ["Retour arrière", "jusqu'au « $ » : revenir"], ["Échap", "revenir à la recherche"]]
    }
  };
}(window));
